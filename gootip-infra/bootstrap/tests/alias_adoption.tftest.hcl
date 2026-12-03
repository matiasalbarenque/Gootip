variables {
  aws_account_id                                  = "254234664925"
  eligibility_gate_passed                         = true
  account_resource_phase_enabled                  = true
  foundation_policy_expansion_enabled             = true
  secrets_manager_kms_key_arn                     = "arn:aws:kms:us-east-2:254234664925:key/00000000-0000-0000-0000-000000000000"
  deployment_application_client_security_group_id = "sg-0123456789abcdef0"
  deployment_db_tunnel_ami_id                     = "ami-0123456789abcdef0"
  deployment_db_tunnel_subnet_id                  = "subnet-0123456789abcdef0"
}

# Match AWS's Lambda service-authorization scopes: function-level alias APIs use
# the unqualified function ARN, while alias-policy APIs and version reads use
# qualified ARNs. See the AWS Lambda Service Authorization Reference and SPEC 04.
run "alias_adoption_permissions_are_human_only_and_exact" {
  command = plan

  assert {
    condition = (
      aws_iam_policy.deployment_administrative_pass_role.name == "GootipTerraformDeployAdministrativePassRole" &&
      aws_iam_role_policy_attachment.deployment_administrative_pass_role.role == "GootipTerraformDeploy" &&
      one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "PublishAuthAndCoreVersions"]).Action == "lambda:PublishVersion" &&
      toset(one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "PublishAuthAndCoreVersions"]).Resource) == toset([
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-auth-dev",
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-core-dev",
      ]) &&
      one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "CreateStableAliases"]).Action == "lambda:CreateAlias" &&
      toset(one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "CreateStableAliases"]).Resource) == toset([
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-auth-dev",
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-core-dev",
      ]) &&
      toset(one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "ReadAndUpdateAliasesOnExactFunctions"]).Action) == toset(["lambda:GetAlias", "lambda:UpdateAlias"]) &&
      toset(one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "ReadAndUpdateAliasesOnExactFunctions"]).Resource) == toset([
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-auth-dev",
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-core-dev",
      ]) &&
      one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "ReadPublishedApiVersionConfiguration"]).Action == "lambda:GetFunctionConfiguration" &&
      toset(one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "ReadPublishedApiVersionConfiguration"]).Resource) == toset([
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-auth-dev:*",
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-core-dev:*",
      ]) &&
      one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "ReadStableAliasPolicies"]).Action == "lambda:GetPolicy" &&
      toset(one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "ReadStableAliasPolicies"]).Resource) == toset([
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-auth-dev:stable",
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-core-dev:stable",
      ]) &&
      one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "AddStableAliasPermissions"]).Action == "lambda:AddPermission" &&
      toset(one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "AddStableAliasPermissions"]).Resource) == toset([
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-auth-dev:stable",
        "arn:aws:lambda:us-east-2:${var.aws_account_id}:function:gootip-core-dev:stable",
      ]) &&
      one([for statement in jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json).Statement : statement if statement.Sid == "AddStableAliasPermissions"]).Condition.StringEquals["lambda:Principal"] == "apigateway.amazonaws.com" &&
      length(jsonencode(jsondecode(data.aws_iam_policy_document.deployment_administrative_pass_role.json))) < 5500
    )
    error_message = "Lambda permissions must use the documented function, alias, and version resource scopes and stay limited to the exact Auth/Core functions."
  }
}
