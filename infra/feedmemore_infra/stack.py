"""Ana stack: Lambda (container image) + EventBridge Scheduler + S3 state + alarm'lar.

Tasarım: claude/aws-altyapi.md
"""

from __future__ import annotations

import json
from pathlib import Path

from aws_cdk import (
    Duration,
    RemovalPolicy,
    Stack,
)
from aws_cdk import aws_budgets as budgets
from aws_cdk import aws_cloudwatch as cw
from aws_cdk import aws_cloudwatch_actions as cw_actions
from aws_cdk import aws_ecr_assets as ecr_assets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_scheduler as scheduler
from aws_cdk import aws_sns as sns
from aws_cdk import aws_sns_subscriptions as subs
from constructs import Construct

REPO_ROOT = Path(__file__).resolve().parents[2]
TIMEZONE = "Europe/Istanbul"


class FeedMeMoreStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        ctx = self.node.try_get_context
        secrets_parameter = ctx("secretsParameter") or "/feedmemore/secrets"
        model_id = ctx("bedrockModelId") or "global.anthropic.claude-haiku-5-5"
        reserved_concurrency = ctx("reservedConcurrency")
        alert_email = ctx("alertEmail")
        budget_usd = float(ctx("budgetUsd") or 5)
        daily_cron = ctx("dailyCron") or "cron(30 7 * * ? *)"
        healthcheck_cron = ctx("healthcheckCron") or "cron(30 8 * * ? *)"

        # --- State: SQLite dosyası + runs/ arşivi ---
        bucket = s3.Bucket(
            self,
            "StateBucket",
            versioned=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
            lifecycle_rules=[
                s3.LifecycleRule(noncurrent_version_expiration=Duration.days(30)),
                s3.LifecycleRule(prefix="runs/", expiration=Duration.days(180)),
            ],
        )

        # --- Lambda ---
        log_group = logs.LogGroup(
            self,
            "Logs",
            retention=logs.RetentionDays.TWO_WEEKS,
            removal_policy=RemovalPolicy.DESTROY,
        )
        fn = lambda_.DockerImageFunction(
            self,
            "Function",
            code=lambda_.DockerImageCode.from_image_asset(
                str(REPO_ROOT),
                platform=ecr_assets.Platform.LINUX_AMD64,
                exclude=["infra", ".git", "data", "tests", ".venv"],
            ),
            architecture=lambda_.Architecture.X86_64,
            memory_size=1024,
            timeout=Duration.minutes(10),
            log_group=log_group,
            # Tek writer garantisi. Yeni hesaplarda düşük concurrency kotası yüzünden
            # reserve edilemiyorsa context ile kapatılabilir; S3 If-Match ikinci korumadır.
            reserved_concurrent_executions=(
                None
                if reserved_concurrency in (None, 0, "0", "none")
                else int(reserved_concurrency)
            ),
            environment={
                "FMM_STORE_BACKEND": "s3",
                "FMM_STATE_BUCKET": bucket.bucket_name,
                "FMM_SECRETS_PARAMETER": secrets_parameter,
                "FMM_BEDROCK_MODEL_ID": model_id,
                "FMM_BEDROCK_REGION": self.region,
                "FMM_TIMEZONE": TIMEZONE,
            },
        )
        # Scheduler Lambda'yı async çağırır. Run idempotent (bugün başarılıysa atlar),
        # yine de çift gönderim riskini düşük tutmak için tek retry.
        fn.configure_async_invoke(retry_attempts=1, max_event_age=Duration.hours(1))

        # --- IAM (least privilege) ---
        bucket.grant_read_write(fn)
        fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ssm:GetParameter"],
                resources=[
                    self.format_arn(
                        service="ssm",
                        resource="parameter",
                        resource_name=secrets_parameter.lstrip("/"),
                    )
                ],
            )
        )
        fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["kms:Decrypt"],
                resources=["*"],
                conditions={"StringEquals": {"kms:ViaService": f"ssm.{self.region}.amazonaws.com"}},
            )
        )
        base_model = (
            model_id.split(".", 1)[1]
            if model_id.startswith(("global.", "eu.", "us."))
            else model_id
        )
        fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["bedrock:InvokeModel"],
                resources=[
                    f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/{model_id}*",
                    f"arn:aws:bedrock:*::foundation-model/{base_model}*",
                    f"arn:aws:bedrock:::foundation-model/{base_model}*",  # global profile
                ],
            )
        )

        # --- EventBridge Scheduler (Europe/Istanbul, DST'yi kendisi yönetir) ---
        scheduler_role = iam.Role(
            self, "SchedulerRole", assumed_by=iam.ServicePrincipal("scheduler.amazonaws.com")
        )
        fn.grant_invoke(scheduler_role)

        for name, expr, job in [
            ("DailySchedule", daily_cron, "daily"),
            ("HealthcheckSchedule", healthcheck_cron, "healthcheck"),
        ]:
            scheduler.CfnSchedule(
                self,
                name,
                schedule_expression=expr,
                schedule_expression_timezone=TIMEZONE,
                flexible_time_window=scheduler.CfnSchedule.FlexibleTimeWindowProperty(mode="OFF"),
                target=scheduler.CfnSchedule.TargetProperty(
                    arn=fn.function_arn,
                    role_arn=scheduler_role.role_arn,
                    input=json.dumps({"job": job}),
                    retry_policy=scheduler.CfnSchedule.RetryPolicyProperty(
                        maximum_retry_attempts=2, maximum_event_age_in_seconds=3600
                    ),
                ),
            )

        # --- Alarm: function tamamen bozulursa (healthcheck de çalışamaz) e-posta ---
        topic = sns.Topic(self, "AlertsTopic")
        if alert_email:
            topic.add_subscription(subs.EmailSubscription(alert_email))
        alarm = cw.Alarm(
            self,
            "ErrorsAlarm",
            metric=fn.metric_errors(period=Duration.minutes(5), statistic="Sum"),
            threshold=1,
            evaluation_periods=1,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        )
        alarm.add_alarm_action(cw_actions.SnsAction(topic))

        # --- Maliyet koruması ---
        if alert_email:
            budgets.CfnBudget(
                self,
                "MonthlyBudget",
                budget=budgets.CfnBudget.BudgetDataProperty(
                    budget_type="COST",
                    time_unit="MONTHLY",
                    budget_limit=budgets.CfnBudget.SpendProperty(amount=budget_usd, unit="USD"),
                ),
                notifications_with_subscribers=[
                    budgets.CfnBudget.NotificationWithSubscribersProperty(
                        notification=budgets.CfnBudget.NotificationProperty(
                            notification_type="ACTUAL",
                            comparison_operator="GREATER_THAN",
                            threshold=80,
                        ),
                        subscribers=[
                            budgets.CfnBudget.SubscriberProperty(
                                subscription_type="EMAIL", address=alert_email
                            )
                        ],
                    )
                ],
            )
