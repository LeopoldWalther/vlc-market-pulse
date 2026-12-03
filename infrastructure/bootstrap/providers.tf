terraform {

  # Require Terraform >=1.2 and <2.0 to avoid accidental incompatible major upgrades.
  required_version = ">= 1.2, < 2.0"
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
  # so all VLC cost falls under the budget filter Project=vlc-housing.
  default_tags {
    tags = {
      Project     = "vlc-housing"
      Repository  = "LeopoldWalther/vlc-market-pulse"
      Environment = "shared"
      ManagedBy   = "terraform"
      Component   = "terraform-state"
    }
  }
}
