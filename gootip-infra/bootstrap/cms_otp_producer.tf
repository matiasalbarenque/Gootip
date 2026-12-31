variable "cms_otp_producer_policy_preparation_enabled" {
  description = "Prepare the dedicated CMS OTP managed policy and allow the deployment role to attach it only to Auth."
  type        = bool
  default     = false
}

locals {
  cms_otp_send_policy_name = "${var.project}-${var.env}-cms-otp-send"
  cms_otp_send_policy_arn  = "${local.iam_account_arn_prefix}:policy/gootip/bootstrap/${local.cms_otp_send_policy_name}"
}

data "aws_iam_policy_document" "cms_otp_send" {
  count = var.cms_otp_producer_policy_preparation_enabled ? 1 : 0

  statement {
    sid       = "SendOnlyToCmsOtpQueue"
    effect    = "Allow"
    actions   = ["sqs:SendMessage"]
    resources = ["arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp"]
  }
}

resource "aws_iam_policy" "cms_otp_send" {
  count       = var.cms_otp_producer_policy_preparation_enabled ? 1 : 0
  name        = local.cms_otp_send_policy_name
  path        = "/gootip/bootstrap/"
  description = "Allow the Auth runtime to send to the exact CMS OTP queue."
  policy      = data.aws_iam_policy_document.cms_otp_send[0].json

  tags = {
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }

  depends_on = [aws_iam_policy.bootstrap_policy_admin_permissions]
}

data "aws_iam_policy_document" "cms_otp_producer_attachment" {
  count = var.cms_otp_producer_policy_preparation_enabled ? 1 : 0

  statement {
    sid       = "AttachOnlyCmsOtpSendPolicyToAuth"
    effect    = "Allow"
    actions   = ["iam:AttachRolePolicy", "iam:DetachRolePolicy"]
    resources = [local.auth_api_role_arn]

    condition {
      test     = "ArnEquals"
      variable = "iam:PolicyARN"
      values   = [aws_iam_policy.cms_otp_send[0].arn]
    }
  }
}

resource "aws_iam_role_policy" "cms_otp_producer_attachment" {
  count  = var.cms_otp_producer_policy_preparation_enabled ? 1 : 0
  name   = "${var.project}-${var.env}-cms-otp-producer-attachment"
  role   = aws_iam_role.terraform_deploy.name
  policy = data.aws_iam_policy_document.cms_otp_producer_attachment[0].json
}
