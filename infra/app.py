#!/usr/bin/env python3
import os

import aws_cdk as cdk
from feedmemore_infra.github_oidc import GithubOidcStack
from feedmemore_infra.stack import FeedMeMoreStack

app = cdk.App()
env = cdk.Environment(
    account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
    region=app.node.try_get_context("region") or "eu-central-1",
)

FeedMeMoreStack(app, "FeedMeMoreStack", env=env)
GithubOidcStack(
    app,
    "GithubOidcStack",
    env=env,
    repo=app.node.try_get_context("githubRepo") or "boranozum/Feed-Me-More",
)

cdk.Tags.of(app).add("project", "feed-me-more")
app.synth()
