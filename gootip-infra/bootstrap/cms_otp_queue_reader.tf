variable "cms_otp_queue_reader_enabled" {
  description = "Temporarily allow the deployment operator to receive messages from the CMS OTP queue."
  type        = bool
  default     = false
}

data "aws_iam_policy_document" "cms_otp_queue_reader" {
  count = var.cms_otp_queue_reader_enabled ? 1 : 0

  statement {
    sid       = "ReceiveOnlyCmsOtpMessages"
    effect    = "Allow"
    actions   = ["sqs:ReceiveMessage"]
    resources = ["arn:${data.aws_partition.current.partition}:sqs:${var.aws_region}:${var.aws_account_id}:${var.project}-${var.env}-cms-otp"]
  }
}

resource "aws_iam_role_policy" "cms_otp_queue_reader" {
  count  = var.cms_otp_queue_reader_enabled ? 1 : 0
  name   = "${var.project}-${var.env}-cms-otp-queue-reader"
  role   = aws_iam_role.terraform_deploy.name
  policy = data.aws_iam_policy_document.cms_otp_queue_reader[0].json
}
