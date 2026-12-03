# Cross-repo tag convention (FEATURE-020): Project, Repository, Environment and
# ManagedBy come from the root's provider default_tags; this module adds only its
# Component so cost can be split by pipeline layer.
locals {
  tags = { Component = "alerting" }
}

terraform {
  required_version = ">= 1.2, < 2.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0, < 6.0"
    }
  }
}

# SNS Topic for Lambda notifications
resource "aws_sns_topic" "lambda_notifications" {
  name         = "${var.environment}-idealista-notifications"
  display_name = "Idealista Listings Collector Notifications (${var.environment})"

  tags = local.tags
}

# Email subscription to SNS topic
resource "aws_sns_topic_subscription" "email_subscription" {
  topic_arn = aws_sns_topic.lambda_notifications.arn
  protocol  = "email"
  endpoint  = var.notification_email
}
