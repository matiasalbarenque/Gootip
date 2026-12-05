# Every provider is mocked; this file never reads or writes AWS or live state.
mock_provider "aws" {

  mock_resource "aws_lambda_function" {
    defaults = { version = "5" }
  }

  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }

  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/mock" }
  }

  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:us-east-2:123456789012:mock" }
  }

  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-2:123456789012:log-group:mock" }
  }

  mock_resource "aws_lambda_layer_version" {
    defaults = { arn = "arn:aws:lambda:us-east-2:123456789012:layer:mock:1" }
  }

  mock_resource "aws_apigatewayv2_api" {
    defaults = {
      execution_arn = "arn:aws:execute-api:us-east-2:123456789012:mockapi"
      api_endpoint  = "https://mockapi.execute-api.us-east-2.amazonaws.com"
    }
  }

  mock_data "aws_availability_zones" {
    defaults = { names = ["us-east-2a", "us-east-2b", "us-east-2c"] }
  }

  mock_data "aws_rds_engine_version" {
    defaults = { latest = false, parameter_group_family = "postgres18", version = "18.6" }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

mock_provider "aws" {
  alias = "billing"
}

override_resource {
  target          = aws_lambda_alias.gootip_auth_stable[0]
  override_during = plan
  values = {
    id         = "gootip-auth-dev/stable"
    arn        = "arn:aws:lambda:us-east-2:123456789012:function:gootip-auth-dev:stable"
    invoke_arn = "arn:aws:apigateway:us-east-2:lambda:path/2015-03-31/functions/arn:aws:lambda:us-east-2:123456789012:function:gootip-auth-dev:stable/invocations"
    region     = "us-east-2"
  }
}

override_resource {
  target          = aws_lambda_alias.gootip_core_stable[0]
  override_during = plan
  values = {
    id         = "gootip-core-dev/stable"
    arn        = "arn:aws:lambda:us-east-2:123456789012:function:gootip-core-dev:stable"
    invoke_arn = "arn:aws:apigateway:us-east-2:lambda:path/2015-03-31/functions/arn:aws:lambda:us-east-2:123456789012:function:gootip-core-dev:stable/invocations"
    region     = "us-east-2"
  }
}

variables {
  aws_account_id                               = "123456789012"
  rds_final_snapshot_identifier                = "gootip-dev-final"
  alarm_notification_email                     = "operator@example.com"
  rds_max_connections                          = 81
  monthly_cost_budget_usd                      = 10
  monthly_cost_budget_actual_threshold_percent = 80
  application_runtime_deployment_enabled       = true
  core_runtime_deployment_enabled              = true
  app_secret_arn                               = "arn:aws:secretsmanager:us-east-2:123456789012:secret:gootip-auth-dev-AbCd12"
  auth_runtime_secret_arn                      = "arn:aws:secretsmanager:us-east-2:123456789012:secret:gootip-dev-auth-runtime-AbCd12"
  core_runtime_secret_arn                      = "arn:aws:secretsmanager:us-east-2:123456789012:secret:gootip-dev-core-runtime-AbCd12"
  application_runtime_boundary_arn             = "arn:aws:iam::123456789012:policy/gootip/bootstrap/GootipApplicationRuntimeBoundary"
  better_auth_url                              = "https://auth.example.test"
}

run "mock_current_release" {
  command = apply

  variables {
    auth_stable_version = "5"
    core_stable_version = "5"
  }

  assert {
    condition = (
      aws_lambda_alias.gootip_auth_stable[0].function_version == "5" &&
      aws_lambda_alias.gootip_core_stable[0].function_version == "5"
    )
    error_message = "The isolated fixture must start at a newer serving release."
  }
}

run "rollback_to_previous_stable" {
  command = plan

  variables {
    auth_stable_version = "1"
    core_stable_version = "1"
  }

  assert {
    condition = (
      aws_lambda_alias.gootip_auth_stable[0].function_version == "1" &&
      aws_lambda_alias.gootip_core_stable[0].function_version == "1" &&
      aws_lambda_function.gootip_auth[0].version == "5" &&
      aws_lambda_function.gootip_core[0].version == "5" &&
      aws_apigatewayv2_integration.auth[0].integration_uri == aws_lambda_alias.gootip_auth_stable[0].invoke_arn &&
      aws_apigatewayv2_integration.core[0].integration_uri == aws_lambda_alias.gootip_core_stable[0].invoke_arn
    )
    error_message = "Rollback must restore only stable targets while keeping published code and alias integrations."
  }
}
