#!/usr/bin/env python3
"""Check Terraform code against the cross-repo AWS tag convention (FEATURE-020).

The convention: every root's ``provider "aws"`` block sets ``default_tags`` with
``Project``, ``Repository``, ``Environment`` and ``ManagedBy``. Resource-level (and
``locals``) tag maps add at most ``Component``; they never repeat the default keys and
never set ``Name``.

Usage:
    python dev/tools/check_tag_convention.py [ROOT ...]   # default: infrastructure

Exits 1 and prints one line per violation when the code does not comply.
"""

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

# Keys owned by provider default_tags (plus Name, which no service here displays).
FORBIDDEN_RESOURCE_KEYS = ("Project", "Repository", "Environment", "ManagedBy", "Name")

ALLOWED_COMPONENTS = frozenset(
    {
        "bronze",
        "silver",
        "gold",
        "orchestration",
        "pipeline-health",
        "storage",
        "alerting",
        "frontend",
        "ci",
        "terraform-state",
    }
)

DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "infrastructure"

# A block header is the text between the previous statement boundary and "{".
_HEADER_RE = re.compile(r"([A-Za-z_][\w-]*(?:\s+\"[^\"]*\")*)\s*$")
_TAGS_ASSIGN_RE = re.compile(r"\btags\s*=\s*\{")
# Matched on the masked text, where string contents are blanked; the name is read
# back from the original text at the same offsets.
_PROVIDER_RE = re.compile(r"\bprovider\s+(\"[^\"]*\")\s*\{")
_HEREDOC_RE = re.compile(r"<<-?\s*([A-Za-z_]\w*)\s*\n")


@dataclass(frozen=True)
class Violation:
    """One breach of the convention.

    Attributes:
        path: File the violation was found in.
        line: 1-based line number.
        rule: Stable rule id (``forbidden-tag-key``, ``missing-default-tags``,
            ``unknown-component``).
        message: Human-readable explanation.
    """

    path: Path
    line: int
    rule: str
    message: str

    def __str__(self) -> str:
        """Format as ``path:line: rule: message``."""
        return f"{self.path}:{self.line}: {self.rule}: {self.message}"


def _blank(segment: str) -> str:
    """Replace every character except newlines with a space (keeps offsets and lines)."""
    return "".join("\n" if ch == "\n" else " " for ch in segment)


def _skip_string(text: str, start: int) -> int:
    """Return the index just past the string literal opening at ``start``.

    Handles escapes and ``${ ... }`` interpolations, which may contain nested strings.
    """
    i = start + 1
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == '"':
            return i + 1
        if text.startswith("${", i):
            i = _skip_interpolation(text, i + 2)
            continue
        i += 1
    return i


def _skip_interpolation(text: str, start: int) -> int:
    """Return the index just past the ``}`` closing an interpolation body at ``start``."""
    depth = 1
    i = start
    while i < len(text) and depth:
        ch = text[i]
        if ch == '"':
            i = _skip_string(text, i)
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        i += 1
    return i


def mask_non_code(text: str) -> str:
    """Blank out comments, string contents and heredoc bodies.

    The result has the same length and line structure as ``text`` so offsets map back
    one-to-one; only code characters (and string quotes) survive. This keeps braces
    inside strings and comments from confusing the block parser.

    Args:
        text: Raw Terraform source.

    Returns:
        The masked source.
    """
    out: List[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "#" or text.startswith("//", i):
            end = text.find("\n", i)
            end = len(text) if end == -1 else end
            out.append(_blank(text[i:end]))
            i = end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = len(text) if end == -1 else end + 2
            out.append(_blank(text[i:end]))
            i = end
        elif ch == '"':
            end = _skip_string(text, i)
            out.append('"' + _blank(text[i + 1 : end - 1]) + '"')
            i = end
        elif text.startswith("<<", i) and (match := _HEREDOC_RE.match(text, i)):
            closing = re.compile(rf"^\s*{match.group(1)}\s*$", re.MULTILINE)
            found = closing.search(text, match.end())
            end = len(text) if found is None else found.end()
            out.append(_blank(text[i:end]))
            i = end
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _matching_brace(masked: str, open_index: int) -> int:
    """Return the index of the ``}`` matching the ``{`` at ``open_index``."""
    depth = 0
    for i in range(open_index, len(masked)):
        if masked[i] == "{":
            depth += 1
        elif masked[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return len(masked) - 1


def _enclosing_header(masked: str, index: int) -> Optional[str]:
    """Return the header word of the innermost block that contains ``index``."""
    depth = 0
    for i in range(index - 1, -1, -1):
        if masked[i] == "}":
            depth += 1
        elif masked[i] == "{":
            if depth == 0:
                match = _HEADER_RE.search(masked[:i])
                return match.group(1).split()[0] if match else None
            depth -= 1
    return None


def _line_of(text: str, index: int) -> int:
    """Return the 1-based line number of ``index``."""
    return text.count("\n", 0, index) + 1


def _tag_maps(masked: str) -> List[Tuple[int, int]]:
    """Return ``(start, end)`` spans of tag maps outside ``default_tags`` blocks."""
    spans: List[Tuple[int, int]] = []
    for match in _TAGS_ASSIGN_RE.finditer(masked):
        if _enclosing_header(masked, match.start()) == "default_tags":
            continue
        brace = match.end() - 1
        spans.append((brace, _matching_brace(masked, brace)))
    return spans


def _check_tag_map(path: Path, text: str, start: int, end: int) -> List[Violation]:
    """Check one resource/locals tag map for forbidden keys and unknown components."""
    violations: List[Violation] = []
    body = text[start:end]
    for key in FORBIDDEN_RESOURCE_KEYS:
        for found in re.finditer(rf"(?<![\w\"]){key}\s*=", body):
            violations.append(
                Violation(
                    path,
                    _line_of(text, start + found.start()),
                    "forbidden-tag-key",
                    f"'{key}' belongs to provider default_tags (or is not used), "
                    "not to a resource tag map",
                )
            )
    for found in re.finditer(r"(?<![\w\"])Component\s*=\s*\"([^\"]*)\"", body):
        if found.group(1) not in ALLOWED_COMPONENTS:
            violations.append(
                Violation(
                    path,
                    _line_of(text, start + found.start()),
                    "unknown-component",
                    f"Component '{found.group(1)}' is not one of "
                    f"{', '.join(sorted(ALLOWED_COMPONENTS))}",
                )
            )
    return violations


def _check_providers(path: Path, text: str, masked: str) -> List[Violation]:
    """Flag every ``provider "aws"`` block that lacks ``default_tags``."""
    violations: List[Violation] = []
    for match in _PROVIDER_RE.finditer(masked):
        if text[match.start(1) : match.end(1)] != '"aws"':
            continue
        brace = match.end() - 1
        block = masked[brace : _matching_brace(masked, brace) + 1]
        if not re.search(r"\bdefault_tags\s*\{", block):
            violations.append(
                Violation(
                    path,
                    _line_of(text, match.start()),
                    "missing-default-tags",
                    'provider "aws" needs a default_tags block with the shared keys',
                )
            )
    return violations


def check_file(path: Path) -> List[Violation]:
    """Check one ``.tf`` file.

    Args:
        path: Terraform file to check.

    Returns:
        All violations found, ordered by line.
    """
    text = path.read_text(encoding="utf-8")
    masked = mask_non_code(text)
    violations = _check_providers(path, text, masked)
    for start, end in _tag_maps(masked):
        violations.extend(_check_tag_map(path, text, start, end))
    return sorted(violations, key=lambda v: v.line)


def check_tree(root: Path) -> List[Violation]:
    """Check every ``.tf`` file under ``root``, skipping ``.terraform`` caches."""
    violations: List[Violation] = []
    for path in sorted(root.rglob("*.tf")):
        if ".terraform" in path.parts:
            continue
        violations.extend(check_file(path))
    return violations


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the checker on the given roots and return the process exit code."""
    roots = [Path(arg) for arg in (argv if argv is not None else sys.argv[1:])]
    violations: List[Violation] = []
    for root in roots or [DEFAULT_ROOT]:
        violations.extend(check_tree(root))
    for violation in violations:
        print(violation)
    if violations:
        print(f"{len(violations)} tag convention violation(s).")
        return 1
    print("Tag convention check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
