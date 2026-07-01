from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest

from evirepair.experiments.evaluate_repair_passk import (
    check_patch_applies,
    format_model_name_override,
    parse_validation_spec,
    pass_at_k_estimate,
    salvage_applicable_patch,
    summarize_passk,
)
from evirepair.experiments.run_chat_compatible_passk import parse_extra_body
from evirepair.llm.prompt_builder import merged_line_ranges
from evirepair.llm.diff_utils import (
    extract_unified_diff,
    repair_unified_diff_headers,
    validate_unified_diff,
)


def test_extract_unified_diff_from_markdown_fence() -> None:
    text = """Here is the patch:
```diff
diff --git a/pkg/a.py b/pkg/a.py
--- a/pkg/a.py
+++ b/pkg/a.py
@@ -1 +1 @@
-old
+new
```
"""
    diff = extract_unified_diff(text)
    assert diff.startswith("diff --git a/pkg/a.py b/pkg/a.py")
    assert "+new" in diff
    assert "```" not in diff
    assert diff.endswith("\n")


def test_extract_unified_diff_trims_explanatory_suffix() -> None:
    text = """diff --git a/pkg/a.py b/pkg/a.py
--- a/pkg/a.py
+++ b/pkg/a.py
@@ -1 +1 @@
-old
+new

This patch updates the old value.
"""
    diff = extract_unified_diff(text)
    assert "This patch" not in diff
    assert diff.endswith("+new\n")


def test_validate_unified_diff_rejects_trailing_text() -> None:
    problems = validate_unified_diff(
        """diff --git a/pkg/a.py b/pkg/a.py
--- a/pkg/a.py
+++ b/pkg/a.py
@@ -1 +1 @@
-old
+new
This prose should not be part of the patch.
"""
    )
    assert "malformed_hunk_line:7" in problems


def test_validate_unified_diff_accepts_code_lines_that_look_like_headers() -> None:
    problems = validate_unified_diff(
        """diff --git a/pkg/a.py b/pkg/a.py
--- a/pkg/a.py
+++ b/pkg/a.py
@@ -1,2 +1,2 @@
--- code value
+++ code value
"""
    )
    assert problems == []


def test_pass_at_k_estimate_matches_known_case() -> None:
    assert pass_at_k_estimate(n=5, c=0, k=5) == 0.0
    assert pass_at_k_estimate(n=5, c=1, k=5) == 1.0
    assert pass_at_k_estimate(n=5, c=1, k=1) == pytest.approx(0.2)


def test_summarize_passk_requires_enough_candidates_for_k() -> None:
    rows = [
        {
            "task_id": "task-1",
            "provider": "local",
            "model": "m",
            "method": "evirepair",
            "noise": "clean",
            "sample_index": 1,
            "parse_success": False,
        },
        {
            "task_id": "task-1",
            "provider": "local",
            "model": "m",
            "method": "evirepair",
            "noise": "clean",
            "sample_index": 2,
            "parse_success": True,
        },
        {
            "task_id": "task-2",
            "provider": "local",
            "model": "m",
            "method": "evirepair",
            "noise": "clean",
            "sample_index": 1,
            "parse_success": False,
        },
    ]
    summary = summarize_passk(rows, [1, 2])
    parse_row = summary[0]
    assert parse_row["metric"] == "parse_success"
    assert parse_row["eligible_tasks@1"] == 2
    assert parse_row["observed_pass@1"] == 0.0
    assert parse_row["eligible_tasks@2"] == 1
    assert parse_row["observed_pass@2"] == 1.0


def test_parse_validation_spec_accepts_sample_labels() -> None:
    sample_index, path = parse_validation_spec("sample05=reports/evirepair.json")
    assert sample_index == 5
    assert path.as_posix() == "reports/evirepair.json"


def test_format_model_name_override_accepts_sample_template() -> None:
    assert (
        format_model_name_override("deepseek/model/run/sample{sample_index02}", 5)
        == "deepseek/model/run/sample05"
    )


def test_parse_extra_body_accepts_deepseek_thinking_controls() -> None:
    body = parse_extra_body('{"thinking":{"type":"disabled"}}')
    assert body["thinking"]["type"] == "disabled"


def test_repair_unified_diff_headers_recounts_hunk_lines() -> None:
    diff = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -10,99 +10,99 @@
 keep
-old
+new
+added
"""
    repaired = repair_unified_diff_headers(diff)
    assert "@@ -10,2 +10,3 @@" in repaired


def test_repair_unified_diff_headers_prefixes_blank_context_lines() -> None:
    diff = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1,3 +1,3 @@
 line1

-old
+new
"""
    repaired = repair_unified_diff_headers(diff)
    assert "\n \n" in repaired
    assert "@@ -1,3 +1,3 @@" in repaired


def test_salvage_applicable_patch_keeps_valid_hunks(tmp_path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("one\nold\nthree\n", encoding="utf-8")
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "add", "a.py"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=repo,
        check=True,
        capture_output=True,
        env={
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
        },
    )
    task = SimpleNamespace(repo_path=repo)
    diff = """diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1,3 +1,3 @@
 one
-old
+new
 three
@@ -20,2 +20,2 @@
 missing
-bad
+good
"""

    assert not check_patch_applies(task, diff)[0]
    salvaged, metadata = salvage_applicable_patch(task, diff)

    assert metadata["patch_salvage_applied"] is True
    assert metadata["patch_salvage_kept_hunks"] == 1
    assert metadata["patch_salvage_removed_hunks"] == 1
    assert check_patch_applies(task, salvaged)[0]
    assert "+new" in salvaged
    assert "+good" not in salvaged


def test_merged_line_ranges_expands_and_merges() -> None:
    assert merged_line_ranges([(10, 20), (25, 30)], total_lines=100, radius=5) == [(5, 35)]
