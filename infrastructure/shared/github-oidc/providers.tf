terraform {

  # Match repo-wide constraint: >=1.2,<2.0 / >=5.0,<6.0
  required_version = ">= 1.2, < 2.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0, < 6.0"
    }
  }

}

# Default provider — account home region.
provider "aws" {
  region = "eu-central-1"

  # Cross-repo tag convention (FEATURE-020): every VLC resource carries these keys,
  # so all VLC cost falls under the budget filter Project=vlc-housing.
  default_tags {
    tags = {
      Project     = "vlc-housing"
      Repository  = "LeopoldWalther/vlc-market-pulse"
      Environment = "shared"
      ManagedBy   = "terraform"
      Component   = "ci"
    }
  }
}
