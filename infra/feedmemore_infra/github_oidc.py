"""GitHub Actions için OIDC provider + deploy role. Bir kez elle deploy edilir:

    cdk deploy GithubOidcStack

Role yalnızca bu repo'nun `production` environment'ındaki job'lardan assume edilebilir ve
yalnızca CDK bootstrap role'lerini (cdk-*) assume edebilir; asıl yetkiler CloudFormation
tarafında kalır.

Job'da `environment:` tanımlıysa GitHub OIDC token'ının `sub` claim'i branch yerine
environment'ı taşır. Repo GitHub'ın immutable subject formatını kullanıyor: owner ve repo
adının yanında sayısal id'leri de var (`repo:<owner>@<owner_id>/<repo>@<repo_id>:environment:<env>`).
Repo adı değişse ya da silinip başkası aynı adı alsa bile id tutmaz. Prefix'i görmek için:
`gh api repos/<repo>/actions/oidc/customization/sub` → `sub_claim_prefix`. Deploy workflow'u `production`
environment'ını kullandığı için trust policy de ona göre; environment'ın "Deployment branches"
ayarı yalnızca `main` olmalı.
"""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, Stack
from aws_cdk import aws_iam as iam
from constructs import Construct

GITHUB_OIDC_URL = "https://token.actions.githubusercontent.com"


class GithubOidcStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        subject_prefix: str,
        environment: str = "production",
        **kwargs,
    ):
        super().__init__(scope, construct_id, **kwargs)

        subject = f"{subject_prefix}:environment:{environment}"
        provider = iam.OpenIdConnectProvider(
            self, "GithubProvider", url=GITHUB_OIDC_URL, client_ids=["sts.amazonaws.com"]
        )
        role = iam.Role(
            self,
            "DeployRole",
            assumed_by=iam.WebIdentityPrincipal(
                provider.open_id_connect_provider_arn,
                conditions={
                    "StringEquals": {
                        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
                    },
                    "StringLike": {"token.actions.githubusercontent.com:sub": subject},
                },
            ),
            max_session_duration=Duration.hours(1),
        )
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["sts:AssumeRole"],
                resources=[f"arn:aws:iam::{self.account}:role/cdk-*"],
            )
        )
        CfnOutput(self, "DeployRoleArn", value=role.role_arn)
