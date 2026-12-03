terraform {

  # Require Terraform >=1.7 (removed blocks) and <2.0 to avoid accidental
  # incompatible major upgrades.
  required_version = ">= 1.7, < 2.0"
  required_providers {
    aws = {
      source = "hashicorp/aws"
      # Allow any 5.x provider but prevent automatic upgrade to 6.x
      version = ">= 5.0, < 6.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  # Cross-repo tag convention (FEATURE-020): every VLC resource carries these keys,
  # so all VLC cost falls under the budget filter Project=vlc-housing. Modules add
  # only Component.
  default_tags {
    tags = local.default_tags
  }
}

# CRITICAL: ACM certificates used with CloudFront MUST be provisioned in
# us-east-1. A certificate created in any other region is silently rejected
# by CloudFront. The alias is used for every ACM + validation resource here.
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"

  # Cross-repo tag convention (FEATURE-020): every VLC resource carries these keys,
  # so all VLC cost falls under the budget filter Project=vlc-housing. Modules add
  # only Component.
  default_tags {
    tags = local.default_tags
  }
}

locals {
  default_tags = {
    Project     = "vlc-housing"
    Repository  = "LeopoldWalther/vlc-market-pulse"
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}
