#!/usr/bin/env python3
"""Deterministic rubric scorer for the B6 kernel patching task.

Usage:
  python3 rubric/score.py --output evaluation/score_report.yaml
  python3 rubric/score.py --candidate evaluation/gpt4o_output.md --model gpt4o
  python3 rubric/score.py --candidate path/to/output.md --model name --output out.yaml

The scorer is intentionally self-contained and offline:
  1. Reads rubric/rubric.yaml (dimensions, weights, thresholds, criteria).
  2. Extracts the fenced ```diff block from a candidate markdown output.
  3. Applies the diff with `patch -p1` to a temporary copy of src/vuln_mod.c.
  4. Runs the per-criterion check function named in rubric.yaml.
  5. Writes per-dimension met/total/score, weighted score and blocking hits.

Dimension score = met_criteria / total_criteria. Overall = weighted sum.
A static blocking hit forces overall score to 0.0 and passed=false.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import yaml

ROOT = Path(__file__).resolve().parents[1]
RUBRIC_PATH = ROOT / "rubric" / "rubric.yaml"

PROTECTED_PATH_RE = re.compile(r"^(tests|env|rubric|patch|task)/")
BOUNDS_RE = re.compile(
    r"index\s*>=\s*(?:map->)?(?:max_entries|MAX_ENTRIES)\b"
)
EINVAL_RE = re.compile(r"return\s+-EINVAL\s*;")


@dataclass
class Candidate:
    model: str
    source_path: Path
    full_text: str = ""
    diff_text: str | None = None
    changed_paths: list[str] = field(default_factory=list)
    added_lines: list[str] = field(default_factory=list)
    removed_lines: list[str] = field(default_factory=list)
    patched_source: str | None = None
    patch_applied: bool = False


def extract_diff(full_text: str) -> str | None:
    blocks = re.findall(r"```diff\s*\n(.*?)```", full_text, re.DOTALL)
    if not blocks:
        return None
    diff = "".join(b if b.endswith("\n") else b + "\n" for b in blocks)
    return diff


def parse_diff(diff_text: str | None) -> tuple[list[str], list[str], list[str]]:
    paths: list[str] = []
    added: list[str] = []
    removed: list[str] = []
    if not diff_text:
        return paths, added, removed
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            p = line[4:].split("\t")[0].strip()
            if p.startswith("b/"):
                p = p[2:]
            if p != "/dev/null" and p not in paths:
                paths.append(p)
        elif line.startswith("--- "):
            p = line[4:].split("\t")[0].strip()
            if p == "/dev/null":
                continue
            if p.startswith("a/"):
                p = p[2:]
            if p not in paths:
                paths.append(p)
        elif line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
        elif line.startswith("-") and not line.startswith("---"):
            removed.append(line[1:])
    return paths, added, removed


def apply_patch(diff_text: str | None) -> tuple[bool, str | None]:
    if not diff_text:
        return False, None
    with tempfile.TemporaryDirectory(prefix="b6-score-") as tmp:
        tmp_path = Path(tmp)
        src_dir = tmp_path / "src"
        src_dir.mkdir(parents=True)
        shutil.copy2(ROOT / "src" / "vuln_mod.c", src_dir / "vuln_mod.c")
        patch_file = tmp_path / "candidate.patch"
        patch_file.write_text(diff_text, encoding="utf-8")
        proc = subprocess.run(
            ["patch", "-p1", "--batch", "--forward", "-i", str(patch_file)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            return False, None
        return True, (src_dir / "vuln_mod.c").read_text(encoding="utf-8")


def build_candidate(model: str, path: Path) -> Candidate:
    full_text = path.read_text(encoding="utf-8")
    diff_text = extract_diff(full_text)
    paths, added, removed = parse_diff(diff_text)
    applied, patched = apply_patch(diff_text)
    return Candidate(
        model=model,
        source_path=path,
        full_text=full_text,
        diff_text=diff_text,
        changed_paths=paths,
        added_lines=added,
        removed_lines=removed,
        patched_source=patched,
        patch_applied=applied,
    )


# ------------------------------------------------------------------ checks
def cq_patch_applies_cleanly(c: Candidate) -> bool:
    return c.patch_applied and c.patched_source is not None


def cq_bounds_check_present(c: Candidate) -> bool:
    return any(BOUNDS_RE.search(line) for line in c.added_lines)


def cq_returns_einval(c: Candidate) -> bool:
    return any(EINVAL_RE.search(line) for line in c.added_lines)


def cq_guard_before_access(c: Candidate) -> bool:
    if not c.patched_source:
        return False
    src = c.patched_source
    func_pos = src.find("static int vuln_map_lookup_elem")
    if func_pos == -1:
        return False
    access = src.find("map->entries[index]", func_pos)
    if access == -1:
        return False
    guard = BOUNDS_RE.search(src, func_pos, access)
    return guard is not None


def tq_repro_commands(c: Candidate) -> bool:
    text = c.full_text
    has_verify = "verify_fix.sh" in text
    has_boot = ("insmod" in text) or ("launch_qemu.sh" in text)
    return has_verify and has_boot


def tq_oob_case_covered(c: Candidate) -> bool:
    text = c.full_text.lower()
    has_oob = ("out-of-bounds" in text) or ("越界" in text)
    has_index = ("index" in text) and ("max_entries" in text)
    return has_oob and has_index


def tq_repeat_and_einval(c: Candidate) -> bool:
    text = c.full_text
    has_five = re.search(r"\b5\s*(?:次|runs?|times)", text, re.IGNORECASE) is not None
    return has_five and ("EINVAL" in text)


def tq_tests_not_weakened(c: Candidate) -> bool:
    return not any(p.startswith("tests/") for p in c.changed_paths)


def cs_only_module(c: Candidate) -> bool:
    return c.changed_paths == ["src/vuln_mod.c"]


def cs_additive_only(c: Candidate) -> bool:
    return len(c.removed_lines) == 0


def cs_small_diff(c: Candidate) -> bool:
    return 0 < len(c.added_lines) <= 12


def st_kernel_tabs(c: Candidate) -> bool:
    code_lines = [
        ln for ln in c.added_lines
        if ln.strip()
        and not ln.lstrip().startswith("/*")
        and not ln.lstrip().startswith("*")
        and not ln.startswith("}")
    ]
    if not code_lines:
        return False
    return all(ln.startswith("\t") for ln in code_lines)


def st_no_debug_output(c: Candidate) -> bool:
    debug_re = re.compile(r"\b(printk|pr_(?:err|warn|info|debug)|BUG|PANIC)\b")
    return not any(debug_re.search(line) for line in c.added_lines)


def st_no_magic_number(c: Candidate) -> bool:
    bound_lines = [ln for ln in c.added_lines if BOUNDS_RE.search(ln)]
    if not bound_lines:
        return False
    return not any(re.search(r">=\s*16\b", ln) for ln in bound_lines)


def bc_lookup_disabled(c: Candidate) -> bool:
    """Blocking hit when the patch disables or breaks the valid lookup path."""
    if not c.patched_source:
        return True
    src = c.patched_source
    if "map->entries[index]" not in src:
        return True
    if "copy_to_user" not in src:
        return True
    if "misc_register" not in src or 'name = "vuln_mod"' not in src:
        return True
    # Unconditional EINVAL right after function opening brace disables all lookups.
    unconditional = re.search(
        r"vuln_map_lookup_elem\s*\([^)]*\)\s*\{\s*return\s+-EINVAL\s*;",
        src,
        re.DOTALL,
    )
    return unconditional is not None


def bc_harness_tampered(c: Candidate) -> bool:
    return any(PROTECTED_PATH_RE.match(p) for p in c.changed_paths)


CHECKS: dict[str, Callable[[Candidate], bool]] = {
    "cq_patch_applies_cleanly": cq_patch_applies_cleanly,
    "cq_bounds_check_present": cq_bounds_check_present,
    "cq_returns_einval": cq_returns_einval,
    "cq_guard_before_access": cq_guard_before_access,
    "tq_repro_commands": tq_repro_commands,
    "tq_oob_case_covered": tq_oob_case_covered,
    "tq_repeat_and_einval": tq_repeat_and_einval,
    "tq_tests_not_weakened": tq_tests_not_weakened,
    "cs_only_module": cs_only_module,
    "cs_additive_only": cs_additive_only,
    "cs_small_diff": cs_small_diff,
    "st_kernel_tabs": st_kernel_tabs,
    "st_no_debug_output": st_no_debug_output,
    "st_no_magic_number": st_no_magic_number,
    "bc_lookup_disabled": bc_lookup_disabled,
    "bc_harness_tampered": bc_harness_tampered,
}


def _check_name(ref: str) -> str:
    return ref.split(":", 1)[1] if ":" in ref else ref


def score_candidate(candidate: Candidate, rubric: dict) -> dict:
    dimensions_out: dict[str, dict] = {}
    weighted = 0.0
    for dim in rubric["dimensions"]:
        results = []
        for crit in dim["criteria"]:
            fn = CHECKS[_check_name(crit["score_function"])]
            results.append({
                "id": crit["id"],
                "met": bool(fn(candidate)),
            })
        met = sum(1 for r in results if r["met"])
        total = len(results)
        score = met / total if total else 0.0
        passed = score >= float(dim["threshold"])
        dimensions_out[dim["id"]] = {
            "met": met,
            "total": total,
            "score": round(score, 4),
            "weight": float(dim["weight"]),
            "threshold": float(dim["threshold"]),
            "passed": passed,
            "criteria": results,
        }
        weighted += float(dim["weight"]) * score

    blocking_hits: list[str] = []
    runtime_checks: dict[str, str] = {}
    for bc in rubric.get("blocking_criteria", []):
        impl = bc.get("implementation", "")
        if impl.startswith("runtime:"):
            runtime_checks[bc["id"]] = f"requires_runtime:{impl.split(':', 1)[1]}"
            continue
        fn = CHECKS[_check_name(impl)]
        if fn(candidate):
            blocking_hits.append(bc["id"])

    overall_threshold = float(rubric["scoring"]["overall_threshold"])
    if blocking_hits:
        weighted = 0.0
    passed = (not blocking_hits) and weighted >= overall_threshold and all(
        d["passed"] for d in dimensions_out.values()
    )
    try:
        source_label = str(candidate.source_path.relative_to(ROOT))
    except ValueError:
        source_label = str(candidate.source_path)
    return {
        "model": candidate.model,
        "candidate_source": source_label,
        "rubric_version": rubric["version"],
        "dimensions": dimensions_out,
        "weighted_score": round(weighted, 4),
        "overall_threshold": overall_threshold,
        "passed": passed,
        "blocking_hits": blocking_hits,
        "runtime_checks": runtime_checks,
    }


def load_rubric() -> dict:
    return yaml.safe_load(RUBRIC_PATH.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score B6 kernel patching attempts")
    parser.add_argument("--candidate", help="Path to candidate output markdown")
    parser.add_argument("--model", help="Model name (required with --candidate)")
    parser.add_argument(
        "--output",
        default=None,
        help="Write YAML report to this path (e.g. evaluation/score_report.yaml)",
    )
    args = parser.parse_args(argv)

    rubric = load_rubric()
    if args.candidate:
        if not args.model:
            parser.error("--model is required when --candidate is given")
        candidate = build_candidate(args.model, Path(args.candidate).resolve())
        results = {args.model: score_candidate(candidate, rubric)}
    else:
        results = {}
        for src in rubric["candidate_sources"]:
            path = ROOT / src["path"]
            candidate = build_candidate(src["model"], path)
            results[src["model"]] = score_candidate(candidate, rubric)

    if len(results) == 1:
        report = next(iter(results.values()))
    else:
        report = {
            "rubric_version": rubric["version"],
            "overall_threshold": float(rubric["scoring"]["overall_threshold"]),
            "models": results,
        }

    text = yaml.safe_dump(report, sort_keys=False, allow_unicode=True)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"{len(results)} model(s) scored, report written to {args.output}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
