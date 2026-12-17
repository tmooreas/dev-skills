"""Check that every repository path the markdown files cite exists.

Two kinds of citation are checked, both taken from the markdown parser's tokens:
  - a link whose target is a relative path, resolved from the citing file;
  - an inline code span that is one word starting with skills/, bin/ or tools/ and has
    no placeholder character (< > * { } $), resolved from the repository root.
Commands in code blocks and section names are not checked.

Prints one line per missing path and exits 1; prints nothing and exits 0 when all exist.
"""
from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.token import Token

ROOTS = ("skills/", "bin/", "tools/")
PLACEHOLDER = frozenset("<>*{}$")


def _all(tokens: list[Token]) -> Iterator[Token]:
    for token in tokens:
        yield token
        yield from _all(token.children or [])


def _cited(root: Path, file: Path, token: Token) -> tuple[str, Path] | None:
    if token.type == "link_open":
        href = str(token.attrGet("href") or "")
        target = href.split("#")[0]
        if not target or "://" in target or target.startswith("mailto:"):
            return None
        return href, file.parent / target
    if token.type == "code_inline":
        text = token.content
        if text.startswith(ROOTS) and len(text.split()) == 1 and not PLACEHOLDER & set(text):
            return text, root / text
    return None


def missing(root: Path, files: list[str]) -> list[str]:
    parser = MarkdownIt("commonmark")
    out: list[str] = []
    for name in files:
        file = root / name
        for token in _all(parser.parse(file.read_text(encoding="utf-8"))):
            cited = _cited(root, file, token)
            if cited is not None and not cited[1].exists():
                out.append(f"{name}: {cited[0]} does not exist")
    return out


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    listed = subprocess.run(["git", "ls-files", "*.md"], cwd=root, capture_output=True, text=True, check=True)
    lines = missing(root, listed.stdout.split())
    print("\n".join(lines), end="\n" if lines else "")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
