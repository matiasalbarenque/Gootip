variables {
  deployment_application_client_security_group_id = "sg-0123456789abcdef0"
  deployment_db_tunnel_ami_id                     = "ami-0123456789abcdef0"
  deployment_db_tunnel_subnet_id                  = "subnet-0123456789abcdef0"
}

variable "aws_account_id" {
  type = string
}

run "ci_deployment_publishes_and_activates_only_exact_existing_apis" {
  command = plan

  assert {
    condition = (
      toset(flatten([one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "PublishAndActivateExactApiVersions"
      ]).Action])) == toset(["lambda:PublishVersion", "lambda:UpdateAlias"]) &&
      toset(one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "PublishAndActivateExactApiVersions"
      ]).Resource) == toset([local.auth_api_function_arn, local.core_api_function_arn]) &&
      alltrue(flatten([
        for document in [
          data.aws_iam_policy_document.cicd_planning_permissions.json,
          data.aws_iam_policy_document.cicd_publishing_permissions.json,
          data.aws_iam_policy_document.cicd_cleanup_permissions.json,
          ] : [for statement in jsondecode(document).Statement : alltrue([
            for action in flatten([statement.Action]) : !contains(["lambda:PublishVersion", "lambda:UpdateAlias"], action)
        ])]
      ]))
    )
    error_message = "Only CI deployment may publish versions and move aliases on the exact two application functions."
  }
}

run "ci_roles_keep_distinct_trust_and_policy_boundaries" {
  command = plan

  override_resource {
    target          = aws_iam_openid_connect_provider.github_actions
    override_during = plan
    values = {
      arn = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
    }
  }

  assert {
    condition = (
      toset(keys(aws_iam_role.cicd)) == toset(["planning", "publishing", "deployment", "cleanup"]) &&
      toset(aws_iam_openid_connect_provider.github_actions.client_id_list) == toset(["sts.amazonaws.com"]) &&
      aws_iam_openid_connect_provider.github_actions.arn == "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
    )
    error_message = "The CI OIDC provider and the four independent roles must have the exact reviewed identities."
  }

  assert {
    condition = alltrue([
      for purpose, subject in local.github_oidc_subjects : (
        subject == (
          purpose == "deployment" ?
          "repo:matiasalbarenque@47302620/Gootip@1448606097:environment:dev" :
          "repo:matiasalbarenque@47302620/Gootip@1448606097:ref:refs/heads/main"
        ) &&
        jsondecode(data.aws_iam_policy_document.cicd_role_trust[purpose].json).Statement[0].Principal.Federated == local.github_oidc_provider_arn &&
        jsondecode(data.aws_iam_policy_document.cicd_role_trust[purpose].json).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:aud"] == "sts.amazonaws.com" &&
        jsondecode(data.aws_iam_policy_document.cicd_role_trust[purpose].json).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] == subject
      )
    ])
    error_message = "Every CI role must trust the exact observed immutable subject, deterministic provider ARN, and audience."
  }
}

run "ci_role_trust_rejects_incorrect_subjects" {
  command = plan

  assert {
    condition = alltrue([
      for purpose, wrong_subject in {
        planning   = "repo:matiasalbarenque@47302620/Gootip@1448606097:ref:refs/heads/feature/test"
        publishing = "repo:matiasalbarenque@47302620/Gootip@1448606097:environment:dev"
        deployment = "repo:matiasalbarenque@47302620/Gootip@1448606097:environment:prod"
        cleanup    = "repo:matiasalbarenque@47302620/Gootip@1448606097:ref:refs/heads/feature/test"
        } : (
        jsondecode(data.aws_iam_policy_document.cicd_role_trust[purpose].json).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] != wrong_subject &&
        !strcontains(local.github_oidc_subjects[purpose], "*")
      )
    ])
    error_message = "Each CI role must reject a wrong branch/environment subject without wildcard trust."
  }

  assert {
    condition = alltrue([
      for purpose in ["planning", "publishing", "deployment", "cleanup"] : (
        jsondecode(data.aws_iam_policy_document.cicd_role_trust[purpose].json).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] != (
          purpose == "deployment" ?
          "repo:matiasalbarenque/Gootip:environment:dev" :
          "repo:matiasalbarenque/Gootip:ref:refs/heads/main"
        )
      )
    ])
    error_message = "Legacy repository-only subjects must not match any CI role trust policy."
  }
}

run "planning_role_cannot_apply_or_read_secrets" {
  command = plan

  assert {
    condition = (
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_planning_permissions.json).Statement : statement
        if statement.Sid == "ReadApplicationStateOnly"
      ]).Action == "s3:GetObject" &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_planning_permissions.json).Statement : statement
        if statement.Sid == "ReadApplicationStateOnly"
      ]).Resource == local.application_state_object_arn &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_planning_permissions.json).Statement : statement
        if statement.Sid == "ManageApplicationPlanLockOnly"
      ]).Resource == local.application_lock_object_arn
    )
    error_message = "Planning may read application state and manage only its lock."
  }

  assert {
    condition = (
      (
        length([
          for statement in jsondecode(data.aws_iam_policy_document.cicd_planning_permissions.json).Statement : statement
          if contains(flatten([statement.Action]), "s3:PutObject") &&
          contains(flatten([statement.Resource]), local.application_state_object_arn)
        ]) == 0
      ) &&
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_planning_permissions.json).Statement : statement.Resource]), local.bootstrap_state_object_arn) &&
      length([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_planning_permissions.json).Statement : statement
        if contains(flatten([statement.Action]), "secretsmanager:GetSecretValue") ||
        contains(flatten([statement.Action]), "lambda:InvokeFunction") ||
        contains(flatten([statement.Action]), "iam:PassRole")
      ]) == 0
    )
    error_message = "Planning must have no state writes, bootstrap-state access, secret values, invokes, or PassRole."
  }
}

run "publisher_and_cleanup_are_confined_to_their_s3_namespaces" {
  command = plan

  assert {
    condition = (
      toset(one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "PublishAndVerifyContentAddressedReleaseObjects"
        ]).Resource) == toset([
        "${local.cicd_artifact_bucket_arn}/releases/dev/*/auth/*/lambda.zip",
        "${local.cicd_artifact_bucket_arn}/releases/dev/*/auth/*/migration-lambda.zip",
        "${local.cicd_artifact_bucket_arn}/releases/dev/*/core/*/lambda.zip",
        "${local.cicd_artifact_bucket_arn}/releases/dev/*/core/*/migration-lambda.zip",
        "${local.cicd_artifact_bucket_arn}/releases/dev/*/rds-ca-layer/*/rds-ca-layer.zip",
      ]) &&
      toset(one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "ListDevReleaseObjects"
        ]).Condition.StringLike["s3:prefix"]) == toset([
        "releases/dev/*/auth/*/lambda.zip",
        "releases/dev/*/auth/*/migration-lambda.zip",
        "releases/dev/*/core/*/lambda.zip",
        "releases/dev/*/core/*/migration-lambda.zip",
        "releases/dev/*/rds-ca-layer/*/rds-ca-layer.zip",
        "releases/dev/candidates/*/*/*.json",
      ]) &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "ListExactActiveReleaseRecord"
      ]).Action == "s3:ListBucket" &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "ListExactActiveReleaseRecord"
      ]).Resource == local.cicd_artifact_bucket_arn &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "ListExactActiveReleaseRecord"
      ]).Condition.StringEquals["s3:prefix"] == "releases/dev/active.json" &&
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement.Action]), "s3:DeleteObject") &&
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement.Action]), "s3:DeleteObjectVersion") &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "ReadExactActiveReleaseRecord"
      ]).Action == "s3:GetObject" &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "ReadExactActiveReleaseRecord"
      ]).Resource == "${local.cicd_artifact_bucket_arn}/releases/dev/active.json" &&
      toset(flatten([one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "PublishAndVerifyCandidateRecords"
      ]).Action])) == toset(["s3:GetObject", "s3:GetObjectVersion", "s3:PutObject"]) &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "PublishAndVerifyCandidateRecords"
      ]).Resource == "${local.cicd_artifact_bucket_arn}/releases/dev/candidates/*/*/*.json" &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_cleanup_permissions.json).Statement : statement
        if statement.Sid == "DeleteOnlyPrivatePlanObjectsAndVersions"
      ]).Resource == "${local.cicd_artifact_bucket_arn}/plans/*" &&
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_cleanup_permissions.json).Statement : statement.Action]), "s3:PutObject")
    )
    error_message = "Publishing can only write content-addressed releases; cleanup can only delete private plans."
  }

  assert {
    condition = (
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement.Action if statement.Sid == "ReadExactActiveReleaseRecord"]), "s3:PutObject") &&
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement.Action if statement.Sid == "ReadExactActiveReleaseRecord"]), "s3:DeleteObject") &&
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_cleanup_permissions.json).Statement : statement.Resource]), "${local.cicd_artifact_bucket_arn}/releases/dev/*")
    )
    error_message = "Publishing may only read the exact active pointer and cannot write or delete it; cleanup cannot access releases."
  }
}

run "deployment_preflight_reads_only_exact_api_functions_and_their_versions" {
  command = plan

  assert {
    condition = (
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "ReadStableApiAliases"
      ]).Action == "lambda:GetAlias" &&
      toset(one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "ReadStableApiAliases"
      ]).Resource) == toset([local.auth_api_function_arn, local.core_api_function_arn]) &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "ReadPublishedApiVersionConfiguration"
      ]).Action == "lambda:GetFunctionConfiguration" &&
      toset(one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "ReadPublishedApiVersionConfiguration"
      ]).Resource) == toset(["${local.auth_api_function_arn}:*", "${local.core_api_function_arn}:*"])
    )
    error_message = "Deployment preflight may read aliases on only Auth/Core and qualified configuration on those exact functions; no writes or unrelated functions are permitted by these grants."
  }
}

run "deployment_passrole_and_capabilities_exclude_admin_and_db_config" {
  command = plan

  assert {
    condition = (
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "ListExactActiveReleaseRecord"
      ]).Action == "s3:ListBucket" &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "ListExactActiveReleaseRecord"
      ]).Resource == local.cicd_artifact_bucket_arn &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "ListExactActiveReleaseRecord"
      ]).Condition.StringEquals["s3:prefix"] == "releases/dev/active.json" &&
      contains(flatten(one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "ReadPublishedReleaseAndActiveRecords"
      ]).Action), "s3:GetObject") &&
      contains(one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "ReadPublishedReleaseAndActiveRecords"
      ]).Resource, "${local.cicd_artifact_bucket_arn}/releases/dev/active.json") &&
      length([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "PromoteVerifiedActiveReleasePointer"
      ]) == 0
    )
    error_message = "Deployment may list only the exact active-pointer prefix, retain its exact GetObject access, and keep promotion disabled by default."
  }

  assert {
    condition = (
      toset(one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "PassOnlyApplicationAndMigrationExecutionRoles"
        ]).Resource) == toset([
        local.auth_migrations_role_arn,
        local.core_migrations_role_arn,
        local.auth_api_role_arn,
        local.core_api_role_arn,
      ]) &&
      !contains(one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "PassOnlyApplicationAndMigrationExecutionRoles"
      ]).Resource, local.administrative_role_arn)
    )
    error_message = "CI deployment may pass only Auth/Core API and migration roles, never the administrative Lambda role."
  }

  assert {
    condition = (
      !contains(local.cicd_deployment_capability_policy_arns, local.deployment_db_config_policy_arn) &&
      !contains(local.cicd_deployment_capability_policy_arns, local.deployment_pass_role_policy_arn) &&
      length([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if contains(flatten([statement.Action]), "lambda:InvokeFunction") &&
        contains(flatten([statement.Resource]), local.db_config_function_arn)
      ]) == 0
    )
    error_message = "CI deployment must not inherit db-config management/invocation or the human PassRole policy."
  }
}

run "active_pointer_promotion_requires_explicit_opt_in" {
  command = plan

  variables {
    active_pointer_promotion_enabled = true
  }

  assert {
    condition = (
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "PromoteVerifiedActiveReleasePointer"
      ]).Action == "s3:PutObject" &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_deployment_permissions.json).Statement : statement
        if statement.Sid == "PromoteVerifiedActiveReleasePointer"
      ]).Resource == "${local.cicd_artifact_bucket_arn}/releases/dev/active.json"
    )
    error_message = "Active-pointer promotion must be enabled only by its explicit opt-in."
  }
}

run "bootstrap_can_manage_only_the_exact_cicd_identities" {
  command = plan

  assert {
    condition = (
      toset(keys(local.cicd_role_arns)) == toset(["planning", "publishing", "deployment", "cleanup"]) &&
      toset(keys(local.cicd_policy_arns)) == toset(["planning", "publishing", "deployment", "cleanup"]) &&
      toset(one([
        for statement in jsondecode(data.aws_iam_policy_document.bootstrap_cicd_admin_permissions.json).Statement : statement
        if statement.Sid == "ManageExactCicdRoles"
      ]).Resource) == toset(values(local.cicd_role_arns)) &&
      toset(one([
        for statement in jsondecode(data.aws_iam_policy_document.bootstrap_cicd_admin_permissions.json).Statement : statement
        if statement.Sid == "ManageExactCicdPolicies"
        ]).Resource) == toset(concat(
        values(local.cicd_policy_arns),
        [local.cicd_planning_refresh_policy_arn],
      )) &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.bootstrap_cicd_admin_permissions.json).Statement : statement
        if statement.Sid == "ManageExactGitHubActionsOidcProvider"
      ]).Resource == local.github_oidc_provider_arn &&
      length(data.aws_iam_policy_document.bootstrap_policy_admin_permissions.json) < 6144 &&
      length(data.aws_iam_policy_document.bootstrap_cicd_admin_permissions.json) < 6144
    )
    error_message = "Bootstrap lifecycle grants must remain bound to the four exact CI roles and policies."
  }
}

run "human_deployment_artifact_bucket_permissions_are_exact_and_not_ci_shared" {
  command = plan

  variables {
    foundation_policy_expansion_enabled = true
    eligibility_gate_passed             = true
    secrets_manager_kms_key_arn         = "arn:aws:kms:us-east-2:254234664925:key/01234567-89ab-cdef-0123-456789abcdef"
  }

  assert {
    condition = (
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Action == "s3:CreateBucket" &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Resource == local.cicd_artifact_bucket_arn &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Condition.StringEquals["aws:RequestedRegion"] == var.aws_region &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Condition.StringEquals["s3:locationconstraint"] == var.aws_region &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Condition.StringEquals["aws:RequestTag/Name"] == local.cicd_artifact_bucket &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Condition.StringEquals["aws:RequestTag/project"] == var.project &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Condition.StringEquals["aws:RequestTag/env"] == var.env &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Condition.StringEquals["aws:RequestTag/managed_by"] == "terraform" &&
      toset(one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Condition["ForAllValues:StringEquals"]["aws:TagKeys"]) == toset(["Name", "project", "env", "managed_by"]) &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "CreateArtifactBucket"
      ]).Condition.Null["aws:TagKeys"] == "false"
    )
    error_message = "Bucket creation must use the exact account-qualified bucket, Region, and complete allowlisted request tags."
  }

  assert {
    condition = (
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "TagArtifactBucket"
      ]).Resource == local.cicd_artifact_bucket_arn &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "TagArtifactBucket"
      ]).Condition.StringEquals["aws:RequestTag/Name"] == local.cicd_artifact_bucket &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "TagArtifactBucket"
      ]).Condition.StringEquals["aws:RequestTag/project"] == var.project &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "TagArtifactBucket"
      ]).Condition.StringEquals["aws:RequestTag/env"] == var.env &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "TagArtifactBucket"
      ]).Condition.StringEquals["aws:RequestTag/managed_by"] == "terraform" &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "TagArtifactBucket"
      ]).Condition.Null["aws:TagKeys"] == "false"
    )
    error_message = "TagResource may only write the four exact required bucket tags."
  }

  assert {
    condition = (
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "PrivateArtifactBucketAcl"
      ]).Resource == local.cicd_artifact_bucket_arn &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "PrivateArtifactBucketAcl"
      ]).Condition.StringEquals["s3:x-amz-acl"] == "private" &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "ConfigureArtifactObjectLock"
      ]).Resource == local.cicd_artifact_bucket_arn
    )
    error_message = "CreateBucket auxiliary permissions must remain limited to its private ACL and exact bucket."
  }

  assert {
    condition = (
      toset(flatten([one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "ReadArtifactBucket"
        ]).Action])) == toset([
        "s3:ListBucket",
        "s3:GetBucketLocation",
        "s3:GetBucketPolicy",
        "s3:GetBucketAcl",
        "s3:GetBucketCORS",
        "s3:GetBucketWebsite",
        "s3:GetBucketVersioning",
        "s3:GetAccelerateConfiguration",
        "s3:GetBucketRequestPayment",
        "s3:GetBucketLogging",
        "s3:GetLifecycleConfiguration",
        "s3:GetReplicationConfiguration",
        "s3:GetEncryptionConfiguration",
        "s3:GetBucketObjectLockConfiguration",
        "s3:GetBucketOwnershipControls",
        "s3:GetBucketPublicAccessBlock",
        "s3:GetBucketTagging",
      ]) &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "ReadArtifactBucket"
      ]).Resource == local.cicd_artifact_bucket_arn &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "ReadArtifactBucket"
      ]).Condition.StringEquals["s3:ResourceAccount"] == var.aws_account_id
    )
    error_message = "Terraform refresh reads must be limited to the exact deployment artifact bucket and owning account."
  }

  assert {
    condition = (
      toset(flatten([one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "ConfigureArtifactBucket"
        ]).Action])) == toset([
        "s3:PutBucketVersioning",
        "s3:PutBucketPublicAccessBlock",
        "s3:PutBucketPolicy",
        "s3:PutBucketOwnershipControls",
        "s3:PutEncryptionConfiguration",
      ]) &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "ConfigureArtifactBucket"
      ]).Resource == local.cicd_artifact_bucket_arn &&
      one([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement : statement
        if statement.Sid == "ConfigureArtifactBucket"
      ]).Condition.StringEquals["s3:ResourceAccount"] == var.aws_account_id &&
      alltrue([
        for statement in jsondecode(data.aws_iam_policy_document.deployment_database_permissions[0].json).Statement :
        statement.Resource == local.cicd_artifact_bucket_arn &&
        alltrue([for action in flatten([statement.Action]) : !strcontains(action, "*") && !startswith(action, "s3:Delete")])
        if contains([
          "CreateArtifactBucket",
          "PrivateArtifactBucketAcl",
          "ConfigureArtifactObjectLock",
          "TagArtifactBucket",
          "ReadArtifactBucket",
          "ConfigureArtifactBucket",
        ], statement.Sid)
      ])
    )
    error_message = "Bucket controls must grant only the requested writes and every artifact statement must name the exact bucket."
  }

  assert {
    condition = (
      aws_iam_role_policy_attachment.deployment_database_permissions[0].role == aws_iam_role.terraform_deploy.name &&
      !contains(local.cicd_deployment_capability_policy_arns, local.deployment_database_policy_arn) &&
      alltrue(flatten([
        for document in [
          data.aws_iam_policy_document.cicd_planning_permissions.json,
          data.aws_iam_policy_document.cicd_publishing_permissions.json,
          data.aws_iam_policy_document.cicd_deployment_permissions.json,
          data.aws_iam_policy_document.cicd_cleanup_permissions.json,
          ] : [
          for statement in jsondecode(document).Statement : alltrue([
            for action in flatten([statement.Action]) : !contains([
              "s3:CreateBucket",
              "s3:TagResource",
              "s3:PutBucketAcl",
              "s3:PutBucketObjectLockConfiguration",
              "s3:PutBucketVersioning",
              "s3:PutBucketPublicAccessBlock",
              "s3:PutBucketPolicy",
              "s3:PutBucketOwnershipControls",
              "s3:PutEncryptionConfiguration",
            ], action)
          ])
        ]
      ]))
    )
    error_message = "Artifact bucket administration must attach only to the human Terraform role, not any of the four CI roles."
  }
}
