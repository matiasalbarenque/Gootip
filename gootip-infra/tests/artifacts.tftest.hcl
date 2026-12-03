mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = {
      names = ["us-east-2a", "us-east-2b", "us-east-2c"]
    }
  }

  mock_data "aws_rds_engine_version" {
    defaults = {
      latest                 = false
      parameter_group_family = "postgres18"
      version                = "18.6"
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }
}

mock_provider "aws" {
  alias = "billing"
}

run "deployment_artifact_storage_is_private_versioned_and_encrypted" {
  command = plan

  variables {
    aws_account_id                               = "123456789012"
    rds_final_snapshot_identifier                = "gootip-dev-final"
    alarm_notification_email                     = "operator@example.com"
    rds_max_connections                          = 81
    monthly_cost_budget_usd                      = 10
    monthly_cost_budget_actual_threshold_percent = 80
  }

  assert {
    condition = (
      aws_s3_bucket.deployment_artifacts.bucket == "gootip-deployment-artifacts-123456789012" &&
      aws_s3_bucket_public_access_block.deployment_artifacts.block_public_acls &&
      aws_s3_bucket_public_access_block.deployment_artifacts.block_public_policy &&
      aws_s3_bucket_public_access_block.deployment_artifacts.ignore_public_acls &&
      aws_s3_bucket_public_access_block.deployment_artifacts.restrict_public_buckets &&
      aws_s3_bucket_ownership_controls.deployment_artifacts.rule[0].object_ownership == "BucketOwnerEnforced" &&
      aws_s3_bucket_versioning.deployment_artifacts.versioning_configuration[0].status == "Enabled" &&
      one(aws_s3_bucket_server_side_encryption_configuration.deployment_artifacts.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "AES256"
    )
    error_message = "Deployment artifacts must use a protected, private, versioned, SSE-S3 bucket with bucket-owner enforced object ownership."
  }

  assert {
    condition = (
      length(jsondecode(local.deployment_artifact_bucket_policy).Statement) == 1 &&
      jsondecode(local.deployment_artifact_bucket_policy).Statement[0].Effect == "Deny" &&
      jsondecode(local.deployment_artifact_bucket_policy).Statement[0].Action == "s3:*" &&
      jsondecode(local.deployment_artifact_bucket_policy).Statement[0].Condition.Bool["aws:SecureTransport"] == "false"
    )
    error_message = "The artifact bucket policy must deny all requests that do not use TLS."
  }
}
