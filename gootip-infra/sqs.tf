resource "aws_sqs_queue" "cms_otp_dead_letter" {
  count                     = var.cms_otp_queue_enabled ? 1 : 0
  name                      = "${var.project}-${var.env}-cms-otp-dlq"
  sqs_managed_sse_enabled   = true
  message_retention_seconds = 1209600
  tags = {
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }
}

resource "aws_sqs_queue" "cms_otp" {
  count                   = var.cms_otp_queue_enabled ? 1 : 0
  name                    = "${var.project}-${var.env}-cms-otp"
  sqs_managed_sse_enabled = true
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.cms_otp_dead_letter[0].arn
    maxReceiveCount     = 5
  })
  tags = {
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }
}

resource "aws_iam_role_policy_attachment" "cms_otp_send" {
  count      = var.cms_otp_producer_enabled ? 1 : 0
  role       = aws_iam_role.lambda[0].name
  policy_arn = "arn:aws:iam::${var.aws_account_id}:policy/gootip/bootstrap/${var.project}-${var.env}-cms-otp-send"
}

data "aws_iam_policy_document" "cms_otp_endpoint" {
  count = var.cms_otp_queue_enabled ? 1 : 0
  statement {
    effect    = "Allow"
    actions   = ["sqs:SendMessage"]
    resources = [aws_sqs_queue.cms_otp[0].arn]
    principals {
      type        = "AWS"
      identifiers = [aws_iam_role.lambda[0].arn]
    }
  }
}

resource "aws_security_group" "cms_otp_endpoint" {
  count       = var.cms_otp_queue_enabled ? 1 : 0
  name        = "${local.name_prefix}-cms-otp-endpoint"
  description = "Private SQS endpoint for Auth."
  vpc_id      = aws_vpc.main.id
  ingress     = []
  egress      = []
  lifecycle {
    ignore_changes = [ingress, egress]
  }
  tags = {
    project    = var.project
    env        = var.env
    managed_by = "terraform"
    purpose    = "cms-otp"
  }
}

resource "aws_vpc_security_group_ingress_rule" "cms_otp_from_auth" {
  count                        = var.cms_otp_queue_enabled ? 1 : 0
  security_group_id            = aws_security_group.cms_otp_endpoint[0].id
  referenced_security_group_id = aws_security_group.application_client.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
  description                  = "HTTPS from Auth to the private SQS endpoint."
}

resource "aws_vpc_security_group_egress_rule" "auth_to_cms_otp" {
  count                        = var.cms_otp_queue_enabled ? 1 : 0
  security_group_id            = aws_security_group.application_client.id
  referenced_security_group_id = aws_security_group.cms_otp_endpoint[0].id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
  description                  = "HTTPS to the private SQS endpoint."
}

resource "aws_vpc_endpoint" "cms_otp_sqs" {
  count               = var.cms_otp_queue_enabled ? 1 : 0
  vpc_id              = aws_vpc.main.id
  service_name        = "com.amazonaws.${var.aws_region}.sqs"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.private[var.secretsmanager_endpoint_subnet_index].id]
  security_group_ids  = [aws_security_group.cms_otp_endpoint[0].id]
  private_dns_enabled = true
  policy              = data.aws_iam_policy_document.cms_otp_endpoint[0].json
  tags = {
    project    = var.project
    env        = var.env
    managed_by = "terraform"
    purpose    = "cms-otp"
  }
}
