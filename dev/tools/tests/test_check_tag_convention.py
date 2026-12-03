"""Tests for the AWS tag convention checker (FEATURE-020 task 20.1)."""

import sys
from pathlib import Path
from typing import List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from check_tag_convention import (  # noqa: E402
    Violation,
    check_file,
    check_tree,
    main,
    mask_non_code,
)

COMPLIANT_PROVIDER = """
provider "aws" {
  region = "eu-central-1"

  default_tags {
    tags = {
      Project     = "vlc-housing"
      Repository  = "LeopoldWalther/vlc-market-pulse"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
"""

COMPLIANT_MODULE = """
locals {
  tags = { Component = "bronze" }
}

resource "aws_lambda_function" "collector" {
  function_name = "${var.environment}-idealista-collector"
  tags          = local.tags
}
"""


def _write(tmp_path: Path, name: str, body: str) -> Path:
    """Write ``body`` to ``tmp_path/name`` and return the path."""
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    return path


def _keys(violations: List[Violation]) -> List[str]:
    """Return the rule ids of ``violations``."""
    return [v.rule for v in violations]


class TestCompliant:
    """Code that follows the convention yields no violation."""

    def test_default_tags_provider_passes(self, tmp_path: Path) -> None:
        """Keys inside default_tags are allowed."""
        assert check_file(_write(tmp_path, "providers.tf", COMPLIANT_PROVIDER)) == []

    def test_component_only_module_passes(self, tmp_path: Path) -> None:
        """A module that sets only Component passes."""
        assert check_file(_write(tmp_path, "main.tf", COMPLIANT_MODULE)) == []


class TestForbiddenKeys:
    """Resource-level tags must not repeat the default keys or Name."""

    @pytest.mark.parametrize(
        "key", ["Project", "Repository", "Environment", "ManagedBy", "Name"]
    )
    def test_each_forbidden_key_is_flagged(self, tmp_path: Path, key: str) -> None:
        """One violation per forbidden key, with its line number."""
        body = (
            f'resource "aws_sns_topic" "t" {{\n  tags = {{\n    {key} = "x"\n  }}\n}}\n'
        )
        violations = check_file(_write(tmp_path, "main.tf", body))
        assert _keys(violations) == ["forbidden-tag-key"]
        assert violations[0].line == 3
        assert key in violations[0].message

    def test_forbidden_key_in_locals_tags_is_flagged(self, tmp_path: Path) -> None:
        """A locals tags map feeding resources is checked as well."""
        body = 'locals {\n  tags = { Component = "gold", Project = "old" }\n}\n'
        assert _keys(check_file(_write(tmp_path, "main.tf", body))) == [
            "forbidden-tag-key"
        ]


class TestProviders:
    """Every aws provider block needs default_tags."""

    def test_provider_without_default_tags_is_flagged(self, tmp_path: Path) -> None:
        """A plain provider block is a violation."""
        body = 'provider "aws" {\n  region = "eu-central-1"\n}\n'
        assert _keys(check_file(_write(tmp_path, "providers.tf", body))) == [
            "missing-default-tags"
        ]

    def test_aliased_provider_without_default_tags_is_flagged(
        self, tmp_path: Path
    ) -> None:
        """The us_east_1 alias needs default_tags too."""
        body = COMPLIANT_PROVIDER + (
            'provider "aws" {\n  alias  = "us_east_1"\n  region = "us-east-1"\n}\n'
        )
        violations = check_file(_write(tmp_path, "providers.tf", body))
        assert _keys(violations) == ["missing-default-tags"]

    def test_other_providers_are_ignored(self, tmp_path: Path) -> None:
        """Only aws providers carry tags."""
        body = 'provider "archive" {}\n'
        assert check_file(_write(tmp_path, "providers.tf", body)) == []


class TestComponent:
    """Component values come from a fixed list."""

    def test_unknown_component_is_flagged(self, tmp_path: Path) -> None:
        """A value outside the list is a violation."""
        body = 'locals {\n  tags = { Component = "platinum" }\n}\n'
        assert _keys(check_file(_write(tmp_path, "main.tf", body))) == [
            "unknown-component"
        ]

    def test_non_literal_component_is_not_flagged(self, tmp_path: Path) -> None:
        """A variable reference cannot be checked statically and is skipped."""
        body = "locals {\n  tags = { Component = var.component }\n}\n"
        assert check_file(_write(tmp_path, "main.tf", body)) == []


class TestMasking:
    """Comments, strings and heredocs never confuse the block parser."""

    def test_comments_and_heredocs_are_ignored(self, tmp_path: Path) -> None:
        """Commented-out providers and braces in heredocs are not code."""
        body = (
            '# provider "aws" { region = "x" }\n'
            '/* tags = { Project = "x" } */\n'
            'variable "v" {\n  description = <<-EOT\n    tags = { Name = "x" }\n  EOT\n}\n'
        )
        assert check_file(_write(tmp_path, "main.tf", body)) == []

    def test_braces_in_interpolated_strings_are_masked(self) -> None:
        """Interpolations with nested quotes keep the text length and line count."""
        text = 'name = "${replace(var.x, "{", "}")}"\n'
        masked = mask_non_code(text)
        assert len(masked) == len(text)
        assert "{" not in masked and "}" not in masked


class TestTree:
    """Tree scan and CLI."""

    def test_tree_skips_terraform_cache(self, tmp_path: Path) -> None:
        """Files under .terraform/ are vendored and ignored."""
        _write(tmp_path, ".terraform/modules/x/providers.tf", 'provider "aws" {}\n')
        _write(tmp_path, "env/providers.tf", COMPLIANT_PROVIDER)
        assert check_tree(tmp_path) == []

    def test_main_exit_codes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Exit 0 on a clean tree, 1 with a printed violation otherwise."""
        _write(tmp_path, "ok/providers.tf", COMPLIANT_PROVIDER)
        assert main([str(tmp_path)]) == 0
        _write(tmp_path, "bad/providers.tf", 'provider "aws" {}\n')
        assert main([str(tmp_path)]) == 1
        assert "missing-default-tags" in capsys.readouterr().out
