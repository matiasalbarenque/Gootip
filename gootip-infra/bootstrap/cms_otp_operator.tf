# The human deployment role creates the infrastructure in the application state.
data "aws_iam_policy_document" "cms_otp_operator" {
  statement {
    sid     = "CreateTaggedCmsOtpQueues"
    effect  = "Allow"
    actions = ["sqs:CreateQueue", "sqs:TagQueue"]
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
    sid     = "ReadExactCmsOtpQueues"
    effect  = "Allow"
    actions = ["sqs:GetQueueAttributes", "sqs:ListQueueTags"]
    resources = [
      "arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp",
      "arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp-dlq",
    ]
  }
}

resource "aws_iam_role_policy" "cms_otp_operator" {
  name   = "${var.project}-${var.env}-cms-otp-infrastructure"
  role   = aws_iam_role.terraform_deploy.name
  policy = data.aws_iam_policy_document.cms_otp_operator.json
}
