"""来源与授权核对器：扫描全目录文件，逐项核对 SOURCES.md 覆盖与许可证字段完整性。

用法：python3 verifier/check_sources.py [--project <dir>]
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

PROJECT_DIR = pathlib.Path(__file__).resolve().parent.parent
ALLOWED_LICENSES = {"MIT", "Apache-2.0", "BSD-3-Clause", "CC0-1.0", "PSF-2.0", "Project-Internal"}
IGNORED_DIR_PARTS = {"__pycache__", ".pytest_cache", ".git", "venv", ".venv", ".mypy_cache"}
IGNORED_SUFFIXES = {".pyc", ".pyo", ".db", ".sqlite", ".sqlite3"}
REQUIRED_COLUMNS = ("文件", "来源", "许可证", "允许训练", "允许改写")

SECRET_PATTERNS = [
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("openai_key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("github_token", re.compile(r"\bghp_[A-Za-z0-9]{36}\b")),
]
PERSONAL_PATTERNS = [
    ("cn_mobile", re.compile(r"(?<![\w.])1[3-9]\d{9}(?![\w.])")),
    ("cn_id_card", re.compile(r"(?<![\w.])[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?![\w.])")),
]


def list_project_files(project_dir: pathlib.Path) -> list[str]:
    files: list[str] = []
    for path in sorted(project_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(project_dir)
        if any(part in IGNORED_DIR_PARTS for part in rel.parts):
            continue
        if path.suffix in IGNORED_SUFFIXES:
            continue
        files.append(rel.as_posix())
    return files


def parse_sources_table(sources_path: pathlib.Path) -> tuple[dict[str, dict[str, str]], list[str]]:
    violations: list[str] = []
    rows: dict[str, dict[str, str]] = {}
    if not sources_path.is_file():
        return rows, ["missing_sources_md: 缺少 SOURCES.md"]
    lines = sources_path.read_text(encoding="utf-8").splitlines()
    header: list[str] | None = None
    table_started = False
    for raw in lines:
        line = raw.strip()
        if not line.startswith("|"):
            if header is not None:
                break
            continue
        table_started = True
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        if header is None:
            header = cells
            if tuple(cells) != REQUIRED_COLUMNS:
                violations.append(f"sources_md_header_invalid: {cells}")
                return rows, violations
            continue
        if len(cells) != len(REQUIRED_COLUMNS):
            violations.append(f"sources_md_row_column_count: {line}")
            continue
        row = dict(zip(REQUIRED_COLUMNS, cells))
        file_key = row["文件"].strip("`")
        if not file_key:
            violations.append("sources_md_empty_file_cell")
            continue
        if file_key in rows:
            violations.append(f"sources_md_duplicate_file: {file_key}")
        rows[file_key] = row
    if header is None or not table_started:
        violations.append("sources_md_missing_table")
    return rows, violations


def scan_content(project_dir: pathlib.Path, files: list[str]) -> list[str]:
    violations: list[str] = []
    for rel in files:
        path = project_dir / rel
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                violations.append(f"forbidden_secret_pattern:{name}:{rel}")
        for name, pattern in PERSONAL_PATTERNS:
            if pattern.search(text):
                violations.append(f"possible_personal_data:{name}:{rel}")
    return violations


def check_sources(project_dir: pathlib.Path) -> list[str]:
    violations: list[str] = []
    rows, parse_violations = parse_sources_table(project_dir / "SOURCES.md")
    violations += parse_violations
    files = list_project_files(project_dir)
    file_set = set(files)
    for rel in files:
        if rel not in rows:
            violations.append(f"unlisted_file: {rel}")
    for rel in sorted(rows):
        if rel not in file_set:
            violations.append(f"listed_file_missing: {rel}")
        row = rows[rel]
        source = row["来源"].strip()
        license_name = row["许可证"].strip("`")
        train = row["允许训练"].strip()
        modify = row["允许改写"].strip()
        if not source:
            violations.append(f"empty_source: {rel}")
        if license_name not in ALLOWED_LICENSES:
            violations.append(f"license_not_allowed: {rel}:{license_name}")
        if train != "是":
            violations.append(f"training_not_allowed: {rel}:{train}")
        if modify != "是":
            violations.append(f"modification_not_allowed: {rel}:{modify}")
    violations += scan_content(project_dir, files)
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--project", default=str(PROJECT_DIR))
    args = parser.parse_args(argv)
    project_dir = pathlib.Path(args.project).resolve()
    violations = check_sources(project_dir)
    if violations:
        print("check_sources: FAIL")
        for item in violations:
            print(f"  - {item}")
        return 1
    print("check_sources: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())