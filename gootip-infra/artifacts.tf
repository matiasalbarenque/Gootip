locals {
  deployment_artifact_bucket_name = "${var.project}-deployment-artifacts-${var.aws_account_id}"
  deployment_artifact_bucket_arn  = "arn:aws:s3:::${local.deployment_artifact_bucket_name}"
  deployment_artifact_bucket_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Action    = "s3:*"
      Resource  = [local.deployment_artifact_bucket_arn, "${local.deployment_artifact_bucket_arn}/*"]
      Principal = "*"
      Condition = {
        Bool = {
          "aws:SecureTransport" = "false"
        }
      }
    }]
  })
}

# No separate access-log destination is approved for this private artifact bucket.
#trivy:ignore:AVD-AWS-0089
resource "aws_s3_bucket" "deployment_artifacts" {
  bucket = local.deployment_artifact_bucket_name

  lifecycle {
    prevent_destroy = true
  }

  tags = {
    Name       = local.deployment_artifact_bucket_name
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }
}

resource "aws_s3_bucket_public_access_block" "deployment_artifacts" {
  bucket                  = aws_s3_bucket.deployment_artifacts.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "deployment_artifacts" {
  bucket = aws_s3_bucket.deployment_artifacts.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_versioning" "deployment_artifacts" {
  bucket = aws_s3_bucket.deployment_artifacts.id

  versioning_configuration {
    status = "Enabled"
  }
}

# The approved bucket contract requires SSE-S3 and excludes customer-managed KMS keys.
#trivy:ignore:AVD-AWS-0132
resource "aws_s3_bucket_server_side_encryption_configuration" "deployment_artifacts" {
  bucket = aws_s3_bucket.deployment_artifacts.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_policy" "deployment_artifacts" {
  bucket = aws_s3_bucket.deployment_artifacts.id
  policy = local.deployment_artifact_bucket_policy

  depends_on = [aws_s3_bucket_public_access_block.deployment_artifacts]
}
