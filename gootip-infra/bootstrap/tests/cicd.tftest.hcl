variables {
  deployment_application_client_security_group_id = "sg-0123456789abcdef0"
  deployment_db_tunnel_ami_id                     = "ami-0123456789abcdef0"
  deployment_db_tunnel_subnet_id                  = "subnet-0123456789abcdef0"
}

variable "aws_account_id" {
  type = string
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
      one([
        for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement
        if statement.Sid == "PublishAndVerifyContentAddressedReleaseObjects"
      ]).Resource == "${local.cicd_artifact_bucket_arn}/releases/dev/*/*/*/*" &&
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement.Action]), "s3:DeleteObject") &&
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
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_publishing_permissions.json).Statement : statement.Resource]), "${local.cicd_artifact_bucket_arn}/releases/dev/active.json") &&
      !contains(flatten([for statement in jsondecode(data.aws_iam_policy_document.cicd_cleanup_permissions.json).Statement : statement.Resource]), "${local.cicd_artifact_bucket_arn}/releases/dev/*")
    )
    error_message = "Publishing cannot promote the active pointer, and cleanup cannot access release objects."
  }
}

run "deployment_passrole_and_capabilities_exclude_admin_and_db_config" {
  command = plan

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
      ]).Resource) == toset(values(local.cicd_policy_arns)) &&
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
