"""Anti-cheat audit: verify no reference-solution code fragments leak into
the task statement, grading tests or model-trial prompt.

Method:
  * collect substantive source lines from ``solution/*.py`` (length >= 28,
    excluding imports, public signatures, decorators, comments and a small
    boilerplate allow-list such as ``with conn.cursor() as cur:``);
  * search those exact stripped lines in ``README.md``, every ``tests/*.py``
    and ``trial/prompt.md`` (when present);
  * also check for the reference solution's unique SQL fragments containing
    ``FOR UPDATE`` or ``membership_seq`` writes outside tests' own SQL.

Prints a JSON report; exits non-zero if any leak is found.
"""
from __future__ import annotations

import argparse
import json
import pathlib

TASK_ROOT = pathlib.Path(__file__).resolve().parents[1]
SOLUTION_DIR = TASK_ROOT / "solution"
MIN_LENGTH = 28

BOILERPLATE = {
    "with conn.cursor() as cur:",
    "try:",
    "finally:",
    "conn.commit()",
    "conn.rollback()",
    "conn.close()",
    "return result",
    "return remaining",
    "return prev_ledger_id",
    "self.generic_visit(node)",
    "return proc.returncode",
    "else:",
    "continue",
    "raise",
}


def _solution_lines() -> tuple[list[dict], list[str]]:
    snippets: list[dict] = []
    files: list[str] = []
    for path in sorted(SOLUTION_DIR.glob("*.py")):
        files.append(path.name)
        for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            stripped = raw.strip()
            if len(stripped) < MIN_LENGTH:
                continue
            if stripped.startswith(("#", "from ", "import ", "def ", "class ", "@")):
                continue
            if stripped in BOILERPLATE:
                continue
            snippets.append(
                {"file": f"solution/{path.name}", "line": lineno, "text": stripped}
            )
    return snippets, files


def _targets() -> list[pathlib.Path]:
    paths: list[pathlib.Path] = []
    readme = TASK_ROOT / "README.md"
    if readme.exists():
        paths.append(readme)
    paths.extend(sorted((TASK_ROOT / "tests").glob("*.py")))
    prompt = TASK_ROOT / "trial" / "prompt.md"
    if prompt.exists():
        paths.append(prompt)
    return paths


def audit() -> dict:
    snippets, solution_files = _solution_lines()
    targets = _targets()
    target_lines: dict[str, list[str]] = {}
    for path in targets:
        rel = path.relative_to(TASK_ROOT).as_posix()
        target_lines[rel] = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]

    leaks: list[dict] = []
    for snippet in snippets:
        for rel, lines in target_lines.items():
            for found_line in lines:
                if snippet["text"] in found_line:
                    leaks.append(
                        {
                            "solution_file": snippet["file"],
                            "solution_line": snippet["line"],
                            "snippet": snippet["text"],
                            "target": rel,
                            "target_line": found_line,
                        }
                    )
    # Explicit check for implementation-only SQL markers in the task statement.
    statement = "\n".join(target_lines.get("README.md", []))
    prompt_text = "\n".join(target_lines.get("trial/prompt.md", []))
    for marker in ("FOR UPDATE", "ON CONFLICT", "UPDATE users SET membership_seq"):
        if marker in statement or marker in prompt_text:
            leaks.append(
                {
                    "solution_file": "solution/*.py",
                    "solution_line": None,
                    "snippet": marker,
                    "target": "README.md/trial/prompt.md",
                    "target_line": marker,
                }
            )
    return {
        "solution_files": solution_files,
        "solution_snippets_checked": len(snippets),
        "targets_scanned": sorted(target_lines),
        "leak_count": len(leaks),
        "leaks": leaks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit reference-solution leakage")
    parser.parse_args(argv)
    report = audit()
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 1 if report["leaks"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
