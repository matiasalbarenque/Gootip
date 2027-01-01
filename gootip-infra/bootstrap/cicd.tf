locals {
  bootstrap_cicd_admin_policy_arn = "${local.iam_account_arn_prefix}:policy/gootip/bootstrap/GootipBootstrapCicdAdminPermissions"
  github_repository_owner         = "matiasalbarenque"
  github_repository_owner_id      = "47302620"
  github_repository_name          = "Gootip"
  github_repository_id            = "1448606097"
  github_oidc_subject_prefix      = "repo:${local.github_repository_owner}@${local.github_repository_owner_id}/${local.github_repository_name}@${local.github_repository_id}"
  github_oidc_issuer_url          = "https://token.actions.githubusercontent.com"
  github_oidc_provider_arn        = "${local.iam_account_arn_prefix}:oidc-provider/token.actions.githubusercontent.com"
  cicd_artifact_bucket            = "gootip-deployment-artifacts-${var.aws_account_id}"
  cicd_artifact_bucket_arn        = "arn:${data.aws_partition.current.partition}:s3:::${local.cicd_artifact_bucket}"

  github_oidc_subjects = {
    planning   = "${local.github_oidc_subject_prefix}:ref:refs/heads/main"
    publishing = "${local.github_oidc_subject_prefix}:ref:refs/heads/main"
    deployment = "${local.github_oidc_subject_prefix}:environment:dev"
    cleanup    = "${local.github_oidc_subject_prefix}:ref:refs/heads/main"
  }

  cicd_roles = {
    planning   = { name = "gootip-ci-planning", path = "/gootip/cicd/planning/" }
    publishing = { name = "gootip-ci-publishing", path = "/gootip/cicd/publishing/" }
    deployment = { name = "gootip-ci-deployment", path = "/gootip/cicd/deployment/" }
    cleanup    = { name = "gootip-ci-cleanup", path = "/gootip/cicd/cleanup/" }
  }

  cicd_role_arns = {
    for purpose, role in local.cicd_roles :
    purpose => "${local.iam_account_arn_prefix}:role${role.path}${role.name}"
  }

  cicd_policy_arns = {
    for purpose in ["planning", "publishing", "deployment", "cleanup"] :
    purpose => "${local.iam_account_arn_prefix}:policy/gootip/cicd/gootip-ci-${purpose}"
  }
  cicd_planning_refresh_policy_arn = "${local.iam_account_arn_prefix}:policy/gootip/cicd/gootip-ci-planning-refresh"

  cicd_deployment_capability_policy_arns = [
    local.deployment_policy_arn,
    local.deployment_auth_migrations_policy_arn,
    local.deployment_core_migrations_policy_arn,
    local.deployment_application_policy_arn,
    local.deployment_api_gateway_policy_arn,
  ]

  cicd_application_role_arns = [
    local.administrative_role_arn,
    local.auth_migrations_role_arn,
    local.core_migrations_role_arn,
    local.auth_api_role_arn,
    local.core_api_role_arn,
  ]

  cicd_application_policy_arns = [
    local.runtime_boundary_arn,
    local.db_config_secrets_policy_arn,
    local.auth_migrations_secrets_policy_arn,
    local.auth_migrations_logs_policy_arn,
    local.auth_migrations_vpc_policy_arn,
    local.core_migrations_secrets_policy_arn,
    local.core_migrations_logs_policy_arn,
    local.core_migrations_vpc_policy_arn,
    local.auth_api_secrets_policy_arn,
    local.auth_api_logs_policy_arn,
    local.auth_api_vpc_policy_arn,
    local.core_api_secrets_policy_arn,
    local.core_api_logs_policy_arn,
    local.core_api_vpc_policy_arn,
  ]

  cicd_planning_log_group_arns = distinct(concat(
    local.observability_log_group_arns,
    local.api_observability_log_group_arns,
    [local.core_migrations_log_group_arn],
  ))
  cicd_planning_api_gateway_read_arn = "arn:${data.aws_partition.current.partition}:apigateway:${var.aws_region}::/apis/nzdgsp46z3"
  cicd_auth_stable_function_arn      = "arn:${data.aws_partition.current.partition}:lambda:${var.aws_region}:${var.aws_account_id}:function:gootip-auth-${var.env}:stable"
  cicd_core_stable_function_arn      = "arn:${data.aws_partition.current.partition}:lambda:${var.aws_region}:${var.aws_account_id}:function:gootip-core-${var.env}:stable"
}

data "aws_iam_policy_document" "cicd_role_trust" {
  for_each = local.cicd_roles

  statement {
    sid     = "AllowExactGitHubActionsSubject"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [local.github_oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [local.github_oidc_subjects[each.key]]
    }
  }
}

data "aws_iam_policy_document" "cicd_planning_permissions" {
  statement {
    sid     = "ReadExactCmsOtpQueues"
    effect  = "Allow"
    actions = ["sqs:GetQueueAttributes", "sqs:GetQueueUrl", "sqs:ListQueueTags"]
    resources = [
      "arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp",
      "arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp-dlq",
    ]
  }
  statement {
    sid       = "ListOnlyApplicationStateAndLocks"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [local.state_bucket_arn]

    condition {
      test     = "StringEquals"
      variable = "s3:prefix"
      values   = [local.application_state_key, local.application_lock_key]
    }

    condition {
      test     = "StringEquals"
      variable = "s3:ResourceAccount"
      values   = [var.aws_account_id]
    }
  }

  statement {
    sid       = "ReadApplicationStateBucketRegion"
    effect    = "Allow"
    actions   = ["s3:GetBucketLocation"]
    resources = [local.state_bucket_arn]

    condition {
      test     = "StringEquals"
      variable = "s3:ResourceAccount"
      values   = [var.aws_account_id]
    }
  }

  statement {
    sid       = "ReadApplicationStateOnly"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = [local.application_state_object_arn]

    condition {
      test     = "StringEquals"
      variable = "s3:ResourceAccount"
      values   = [var.aws_account_id]
    }
  }

  statement {
    sid       = "ManageApplicationPlanLockOnly"
    effect    = "Allow"
    actions   = ["s3:DeleteObject", "s3:GetObject", "s3:PutObject"]
    resources = [local.application_lock_object_arn]

    condition {
      test     = "StringEquals"
      variable = "s3:ResourceAccount"
      values   = [var.aws_account_id]
    }
  }

  statement {
    sid       = "ReadAndWritePrivatePlanObjects"
    effect    = "Allow"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${local.cicd_artifact_bucket_arn}/plans/*"]
  }

  statement {
    sid       = "ListPrivatePlanPrefix"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [local.cicd_artifact_bucket_arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["plans/*"]
    }
  }

  statement {
    sid    = "ReadRegionalTerraformInventory"
    effect = "Allow"
    actions = [
      "ec2:DescribeAvailabilityZones",
      "ec2:DescribeNetworkInterfaces",
      "ec2:DescribeRouteTables",
      "ec2:DescribeSecurityGroups",
      "ec2:DescribeSubnets",
      "ec2:DescribeVpcEndpoints",
      "ec2:DescribeVpcs",
      "logs:DescribeLogGroups",
      "rds:DescribeDBEngineVersions",
      "rds:DescribeDBInstances",
      "rds:DescribeDBParameterGroups",
      "rds:DescribeDBSnapshots",
      "rds:DescribeDBSubnetGroups",
      "rds:DescribeOrderableDBInstanceOptions",
      "rds:DescribePendingMaintenanceActions",
      "servicequotas:ListServiceQuotas",
    ]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = [var.aws_region]
    }
  }

  statement {
    sid    = "ReadExactApplicationFunctions"
    effect = "Allow"
    actions = [
      "lambda:GetAlias",
      "lambda:GetFunction",
      "lambda:GetFunctionCodeSigningConfig",
      "lambda:GetFunctionConcurrency",
      "lambda:GetFunctionConfiguration",
      "lambda:GetLayerVersion",
      "lambda:GetPolicy",
      "lambda:ListTags",
      "lambda:ListVersionsByFunction",
    ]
    resources = [
      local.db_config_function_arn,
      local.auth_migrations_function_arn,
      local.core_migrations_function_arn,
      local.auth_api_function_arn,
      local.core_api_function_arn,
      "${local.foundation_layer_arn}:*",
    ]
  }

  statement {
    sid    = "ReadExactApplicationRoles"
    effect = "Allow"
    actions = [
      "iam:GetRole",
      "iam:ListAttachedRolePolicies",
      "iam:ListRolePolicies",
    ]
    resources = local.cicd_application_role_arns
  }

  statement {
    sid       = "ReadExactApplicationPolicies"
    effect    = "Allow"
    actions   = ["iam:GetPolicy", "iam:GetPolicyVersion"]
    resources = local.cicd_application_policy_arns
  }

}

data "aws_iam_policy_document" "cicd_planning_refresh_permissions" {
  statement {
    sid    = "ReadExactReleaseArtifactBucketConfiguration"
    effect = "Allow"
    actions = [
      "s3:GetAccelerateConfiguration",
      "s3:GetBucketAcl",
      "s3:GetBucketCORS",
      "s3:GetBucketLogging",
      "s3:GetBucketObjectLockConfiguration",
      "s3:GetBucketOwnershipControls",
      "s3:GetBucketPublicAccessBlock",
      "s3:GetBucketRequestPayment",
      "s3:GetBucketTagging",
      "s3:GetBucketVersioning",
      "s3:GetBucketWebsite",
      "s3:ListTagsForResource",
      "s3:GetEncryptionConfiguration",
      "s3:GetLifecycleConfiguration",
      "s3:GetReplicationConfiguration",
      "s3:ListBucket",
    ]
    resources = [local.cicd_artifact_bucket_arn]

    condition {
      test     = "StringEquals"
      variable = "s3:ResourceAccount"
      values   = [var.aws_account_id]
    }
  }

  statement {
    sid       = "ReadExactDbConfigPolicies"
    effect    = "Allow"
    actions   = ["iam:GetPolicy", "iam:GetPolicyVersion"]
    resources = [local.db_config_logs_policy_arn, local.db_config_vpc_policy_arn]
  }

  statement {
    sid    = "ReadRegionalVpcAttributes"
    effect = "Allow"
    actions = [
      "ec2:DescribeVpcAttribute",
    ]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = [var.aws_region]
    }
  }

  statement {
    sid    = "ReadExactStableLambdaPolicies"
    effect = "Allow"
    actions = [
      "lambda:GetPolicy",
    ]
    resources = [
      local.cicd_auth_stable_function_arn,
      local.cicd_core_stable_function_arn,
    ]
  }

  statement {
    sid    = "ReadExactOperationalAlarms"
    effect = "Allow"
    actions = [
      "cloudwatch:DescribeAlarms",
      "cloudwatch:ListTagsForResource",
    ]
    resources = local.observability_alarm_arns
  }

  statement {
    sid    = "ReadRegionalTerraformRefreshInventory"
    effect = "Allow"
    actions = [
      "ec2:DescribeInstanceCreditSpecifications",
      "ec2:DescribeInstanceConnectEndpoints",
      "ec2:DescribeInstances",
      "ec2:DescribeNetworkAcls",
      "ec2:DescribeInstanceStatus",
      "ec2:DescribeInstanceTypes",
      "ec2:DescribePrefixLists",
      "ec2:DescribeSecurityGroupRules",
      "ec2:DescribeTags",
      "ec2:DescribeVolumes",
    ]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = [var.aws_region]
    }
  }

  # DescribeInstanceAttribute supports instance ARNs and resource-tag conditions.
  statement {
    sid     = "ReadTaggedDbTunnelInstanceAttributes"
    effect  = "Allow"
    actions = ["ec2:DescribeInstanceAttribute"]
    resources = [
      "arn:${data.aws_partition.current.partition}:ec2:${var.aws_region}:${var.aws_account_id}:instance/*",
    ]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/project"
      values   = [var.project]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/env"
      values   = [var.env]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/managed_by"
      values   = ["terraform"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/purpose"
      values   = ["db-tunnel"]
    }
  }

  statement {
    sid       = "ReadExactArtifactBucketPolicy"
    effect    = "Allow"
    actions   = ["s3:GetBucketPolicy"]
    resources = [local.cicd_artifact_bucket_arn]
  }

  statement {
    sid       = "ReadExactApplicationLogGroupTags"
    effect    = "Allow"
    actions   = ["logs:ListTagsForResource"]
    resources = local.cicd_planning_log_group_arns
  }

  statement {
    sid     = "ReadExactFoundationParameterValues"
    effect  = "Allow"
    actions = ["rds:DescribeDBParameters"]
    resources = [
      local.foundation_parameter_group_arn,
      local.postgres18_parameter_group_arn,
    ]
  }

  statement {
    sid       = "ReadExactOperationalAlarmTopic"
    effect    = "Allow"
    actions   = ["sns:GetTopicAttributes"]
    resources = [local.observability_topic_arn]
  }

  # SNS authorizes subscription attribute reads against the owning topic ARN.
  statement {
    sid       = "ReadExactOperationalAlarmSubscription"
    effect    = "Allow"
    actions   = ["sns:GetSubscriptionAttributes"]
    resources = [local.observability_topic_arn]
  }

  # The provider tolerates AccessDenied from ListSubscriptionsByTopic.
  statement {
    sid       = "ReadExactOperationalAlarmTopicTags"
    effect    = "Allow"
    actions   = ["sns:ListTagsForResource"]
    resources = [local.observability_topic_arn]
  }

  statement {
    sid       = "ReadExactMonthlyBudget"
    effect    = "Allow"
    actions   = ["budgets:ViewBudget"]
    resources = [local.observability_budget_arn]
  }

  statement {
    sid       = "ReadExactMonthlyBudgetTags"
    effect    = "Allow"
    actions   = ["budgets:ListTagsForResource"]
    resources = [local.observability_budget_arn]
  }

  statement {
    sid     = "ReadExactApplicationParameterGroupTags"
    effect  = "Allow"
    actions = ["rds:ListTagsForResource"]
    resources = [
      local.foundation_parameter_group_arn,
      local.postgres18_parameter_group_arn,
    ]
  }

  statement {
    sid     = "ReadExactApplicationDbSubnetGroupTags"
    effect  = "Allow"
    actions = ["rds:ListTagsForResource"]
    resources = [
      "arn:${data.aws_partition.current.partition}:rds:${var.aws_region}:${var.aws_account_id}:subgrp:${var.project}-${var.env}",
    ]
  }

  statement {
    sid     = "ReadOnlyPreparedHttpApi"
    effect  = "Allow"
    actions = ["apigateway:GET"]
    resources = [
      local.cicd_planning_api_gateway_read_arn,
      "${local.cicd_planning_api_gateway_read_arn}/*",
    ]
  }
}

data "aws_iam_policy_document" "cicd_publishing_permissions" {
  statement {
    sid       = "ReadReleaseBucketRegion"
    effect    = "Allow"
    actions   = ["s3:GetBucketLocation"]
    resources = [local.cicd_artifact_bucket_arn]
  }

  statement {
    sid       = "ListDevReleaseObjects"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [local.cicd_artifact_bucket_arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values = [
        "releases/dev/*/auth/*/lambda.zip",
        "releases/dev/*/auth/*/migration-lambda.zip",
        "releases/dev/*/core/*/lambda.zip",
        "releases/dev/*/core/*/migration-lambda.zip",
        "releases/dev/*/rds-ca-layer/*/rds-ca-layer.zip",
        "releases/dev/candidates/*/*/*.json",
      ]
    }
  }

  statement {
    sid       = "ListExactActiveReleaseRecord"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [local.cicd_artifact_bucket_arn]

    condition {
      test     = "StringEquals"
      variable = "s3:prefix"
      values   = ["releases/dev/active.json"]
    }
  }

  statement {
    sid     = "PublishAndVerifyContentAddressedReleaseObjects"
    effect  = "Allow"
    actions = ["s3:GetObject", "s3:GetObjectVersion", "s3:PutObject"]
    resources = [
      "${local.cicd_artifact_bucket_arn}/releases/dev/*/auth/*/lambda.zip",
      "${local.cicd_artifact_bucket_arn}/releases/dev/*/auth/*/migration-lambda.zip",
      "${local.cicd_artifact_bucket_arn}/releases/dev/*/core/*/lambda.zip",
      "${local.cicd_artifact_bucket_arn}/releases/dev/*/core/*/migration-lambda.zip",
      "${local.cicd_artifact_bucket_arn}/releases/dev/*/rds-ca-layer/*/rds-ca-layer.zip",
    ]
  }

  statement {
    sid       = "ReadExactActiveReleaseRecord"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = ["${local.cicd_artifact_bucket_arn}/releases/dev/active.json"]
  }

  statement {
    sid       = "PublishAndVerifyCandidateRecords"
    effect    = "Allow"
    actions   = ["s3:GetObject", "s3:GetObjectVersion", "s3:PutObject"]
    resources = ["${local.cicd_artifact_bucket_arn}/releases/dev/candidates/*/*/*.json"]
  }
}

# PassRole is limited to four exact application/migration roles and Lambda.
#trivy:ignore:AVD-AWS-0342
data "aws_iam_policy_document" "cicd_deployment_permissions" {
  statement {
    sid    = "PublishAndRenderCmsSignInCodeTemplate"
    effect = "Allow"
    actions = [
      "ses:CreateEmailTemplate",
      "ses:GetEmailTemplate",
      "ses:TestRenderEmailTemplate",
      "ses:UpdateEmailTemplate",
    ]
    resources = ["arn:${data.aws_partition.current.partition}:ses:${var.aws_region}:${var.aws_account_id}:template/cms-sign-in-code"]
  }

  statement {
    sid     = "CreateTaggedCmsOtpQueues"
    effect  = "Allow"
    actions = ["sqs:CreateQueue"]
    resources = [
      "arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp",
      "arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp-dlq",
    ]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = [var.aws_region]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/project"
      values   = [var.project]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/env"
      values   = [var.env]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/managed_by"
      values   = ["terraform"]
    }
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "aws:TagKeys"
      values   = ["project", "env", "managed_by"]
    }
    condition {
      test     = "Null"
      variable = "aws:TagKeys"
      values   = ["false"]
    }
  }
  statement {
    sid     = "MaintainExactCmsOtpQueues"
    effect  = "Allow"
    actions = ["sqs:GetQueueAttributes", "sqs:GetQueueUrl", "sqs:ListQueueTags", "sqs:SetQueueAttributes", "sqs:TagQueue"]
    resources = [
      "arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp",
      "arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp-dlq",
    ]
  }
  # UpdateAlias authorizes the parent function, so IAM covers all its aliases.
  statement {
    sid       = "PublishAndActivateExactApiVersions"
    effect    = "Allow"
    actions   = ["lambda:PublishVersion", "lambda:UpdateAlias"]
    resources = [local.auth_api_function_arn, local.core_api_function_arn]
  }

  statement {
    sid       = "ReadStableApiAliases"
    effect    = "Allow"
    actions   = ["lambda:GetAlias"]
    resources = [local.auth_api_function_arn, local.core_api_function_arn]
  }

  statement {
    sid       = "ReadPublishedApiVersionConfiguration"
    effect    = "Allow"
    actions   = ["lambda:GetFunctionConfiguration"]
    resources = ["${local.auth_api_function_arn}:*", "${local.core_api_function_arn}:*"]
  }

  statement {
    sid     = "PassOnlyApplicationAndMigrationExecutionRoles"
    effect  = "Allow"
    actions = ["iam:PassRole"]
    resources = [
      local.auth_migrations_role_arn,
      local.core_migrations_role_arn,
      local.auth_api_role_arn,
      local.core_api_role_arn,
    ]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["lambda.amazonaws.com"]
    }
  }

  statement {
    sid     = "ReadPublishedReleaseAndActiveRecords"
    effect  = "Allow"
    actions = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = [
      "${local.cicd_artifact_bucket_arn}/plans/*",
      "${local.cicd_artifact_bucket_arn}/releases/dev/*/*/*/*",
      "${local.cicd_artifact_bucket_arn}/releases/dev/active.json",
    ]
  }

  statement {
    sid       = "ListExactActiveReleaseRecord"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [local.cicd_artifact_bucket_arn]

    condition {
      test     = "StringEquals"
      variable = "s3:prefix"
      values   = ["releases/dev/active.json"]
    }
  }

  dynamic "statement" {
    for_each = var.active_pointer_promotion_enabled ? [true] : []

    content {
      sid       = "PromoteVerifiedActiveReleasePointer"
      effect    = "Allow"
      actions   = ["s3:PutObject"]
      resources = ["${local.cicd_artifact_bucket_arn}/releases/dev/active.json"]
    }
  }
}

data "aws_iam_policy_document" "cicd_cleanup_permissions" {
  statement {
    sid       = "ListOnlyPrivatePlanVersions"
    effect    = "Allow"
    actions   = ["s3:ListBucketVersions"]
    resources = [local.cicd_artifact_bucket_arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["plans/*"]
    }
  }

  statement {
    sid       = "DeleteOnlyPrivatePlanObjectsAndVersions"
    effect    = "Allow"
    actions   = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
    resources = ["${local.cicd_artifact_bucket_arn}/plans/*"]
  }
}

resource "aws_iam_openid_connect_provider" "github_actions" {
  url            = local.github_oidc_issuer_url
  client_id_list = ["sts.amazonaws.com"]

  tags = {
    Name       = "gootip-github-actions"
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }

  depends_on = [aws_iam_role_policy_attachment.bootstrap_cicd_admin_permissions]
}

resource "aws_iam_role" "cicd" {
  for_each = local.cicd_roles

  name                 = each.value.name
  path                 = each.value.path
  assume_role_policy   = data.aws_iam_policy_document.cicd_role_trust[each.key].json
  max_session_duration = 3600

  tags = {
    Name       = each.value.name
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }

  depends_on = [aws_iam_role_policy_attachment.bootstrap_cicd_admin_permissions]
}

resource "aws_iam_policy" "cicd" {
  for_each = local.cicd_roles

  name        = "gootip-ci-${each.key}"
  path        = "/gootip/cicd/"
  description = "Gootip GitHub Actions ${each.key} permissions."
  policy = {
    planning   = data.aws_iam_policy_document.cicd_planning_permissions.json
    publishing = data.aws_iam_policy_document.cicd_publishing_permissions.json
    deployment = data.aws_iam_policy_document.cicd_deployment_permissions.json
    cleanup    = data.aws_iam_policy_document.cicd_cleanup_permissions.json
  }[each.key]

  tags = {
    Name       = "gootip-ci-${each.key}"
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }

  depends_on = [aws_iam_role_policy_attachment.bootstrap_cicd_admin_permissions]
}

resource "aws_iam_policy" "cicd_planning_refresh" {
  name        = "gootip-ci-planning-refresh"
  path        = "/gootip/cicd/"
  description = "Read-only Terraform refresh permissions for exact application resources."
  policy      = data.aws_iam_policy_document.cicd_planning_refresh_permissions.json

  tags = {
    Name       = "gootip-ci-planning-refresh"
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }

  depends_on = [aws_iam_role_policy_attachment.bootstrap_cicd_admin_permissions]
}

resource "aws_iam_role_policy_attachment" "cicd" {
  for_each = local.cicd_roles

  role       = aws_iam_role.cicd[each.key].name
  policy_arn = aws_iam_policy.cicd[each.key].arn
}

resource "aws_iam_role_policy_attachment" "cicd_planning_refresh" {
  role       = aws_iam_role.cicd["planning"].name
  policy_arn = aws_iam_policy.cicd_planning_refresh.arn
}

resource "aws_iam_role_policy_attachment" "cicd_deployment_capabilities" {
  for_each = toset(local.cicd_deployment_capability_policy_arns)

  role       = aws_iam_role.cicd["deployment"].name
  policy_arn = each.value
}
