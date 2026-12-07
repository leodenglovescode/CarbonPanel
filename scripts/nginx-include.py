#!/usr/bin/env python3
"""Manage CarbonPanel's explicit include inside nginx's top-level http block."""

import os
from pathlib import Path
import re
import shutil
import sys
import tempfile


def update_config(path: Path, include: str, enabled: bool) -> None:
    path = path.resolve(strict=True)
    source = path.read_text()
    managed = f"\n    # CarbonPanel managed include\n    include {include};\n"
    if managed in source:
        if enabled:
            return
        updated = source.replace(managed, "", 1)
    elif not enabled:
        return
    else:
        # Ignore block delimiters inside comments, quoted values and variables.
        tokens = re.finditer(r"""#[^\n]*|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|\$\{[^}]*\}|[{};]|(?:\\.|[^\\\s{};#])+""", source)
        depth = 0
        directive = []
        for token in tokens:
            value = token.group()
            if value.startswith("#"):
                continue
            if value == "{":
                if depth == 0 and directive == ["http"]:
                    updated = source[:token.end()] + managed + source[token.end():]
                    break
                depth += 1
                directive.clear()
            elif value in ("}", ";"):
                if value == "}":
                    depth -= 1
                directive.clear()
            else:
                directive.append(value)
        else:
            raise ValueError(f"No top-level http block in {path}")
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as candidate:
        candidate_path = Path(candidate.name)
        try:
            candidate.write(updated)
            candidate.flush()
            metadata = path.stat()
            os.chown(candidate_path, metadata.st_uid, metadata.st_gid)
            shutil.copystat(path, candidate_path)
            candidate_path.replace(path)
        finally:
            candidate_path.unlink(missing_ok=True)


if __name__ == "__main__":
    update_config(Path(sys.argv[2]), sys.argv[3], enabled=sys.argv[1] == "add")
