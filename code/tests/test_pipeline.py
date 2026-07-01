from __future__ import annotations

from pathlib import Path

from evirepair.analysis import compute_metrics
from evirepair.baselines import BM25StructuralSelector, IssueCoverageSelector, TFIDFSelector
from evirepair.context_pool import build_context_pool, build_retrieval_query
from evirepair.context_pool import annotate_issue_signals, compact_issue_text
from evirepair.evidence_selector import EviRepairSelector
from evirepair.gt_extractor import enrich_task_ground_truth
from evirepair.injections import apply_noise
from evirepair.schema import ContextUnit
from evirepair.task_loader import load_tasks


FIXTURE_TASKS = Path(__file__).parents[1] / "data" / "fixtures" / "tasks.jsonl"


def test_fixture_pipeline_reaches_ground_truth_function() -> None:
    task = load_tasks(FIXTURE_TASKS)[0]
    enrich_task_ground_truth(task)
    contexts, _ = build_context_pool(task)
    noisy_contexts, manifest = apply_noise(task, contexts, "combined")
    assert manifest
    query = build_retrieval_query(task)

    result = EviRepairSelector(use_risk=True).select(
        query,
        noisy_contexts,
        token_budget=2400,
        top_k=10,
    )
    metrics = compute_metrics(task, noisy_contexts, result, top_k=10)
    assert metrics["file_recall_at_k"] == 1.0
    assert metrics["function_recall_at_k"] == 1.0
    assert metrics["misleading_selection_rate"] <= 0.2


def test_fixture_baselines_produce_budgeted_selections() -> None:
    task = load_tasks(FIXTURE_TASKS)[0]
    enrich_task_ground_truth(task)
    contexts, _ = build_context_pool(task)
    noisy_contexts, _manifest = apply_noise(task, contexts, "combined")
    query = build_retrieval_query(task)

    for selector in [TFIDFSelector(), IssueCoverageSelector(), BM25StructuralSelector()]:
        result = selector.select(
            query,
            noisy_contexts,
            token_budget=2400,
            top_k=10,
        )
        metrics = compute_metrics(task, noisy_contexts, result, top_k=10)
        assert metrics["method"] == selector.name
        assert metrics["selected_contexts"] <= 11
        assert metrics["prompt_tokens"] <= 2400


def test_failing_test_signals_are_structured() -> None:
    context = ContextUnit(
        task_id="task",
        context_id="test::tests/test_parser.py::test_handles_rst",
        type="test",
        source_file="tests/test_parser.py",
        start_line=1,
        end_line=20,
        text="def test_handles_rst(): pass",
        token_count=4,
        symbol="test_handles_rst",
        metadata={
            "_direct_symbol_candidates": ["test_handles_rst"],
            "_raw_path_parts": ["tests", "test_parser.py"],
        },
    )
    annotate_issue_signals(
        "Parser should handle rst input.",
        [context],
        failing_tests=["tests/test_parser.py::test_handles_rst"],
    )
    assert context.metadata["failing_test_hit"] is True
    assert context.metadata["failing_test_path_count"] >= 1
    assert context.metadata["failing_test_symbol_count"] == 1


def test_exception_target_and_test_filename_anchor_implementation() -> None:
    issue = (
        "TypeError: RST.__init__() got an unexpected keyword argument "
        "'header_rows'\n"
        '  File "/site-packages/astropy/io/ascii/connect.py", line 26, in io_write'
    )
    stack_context = ContextUnit(
        task_id="task",
        context_id="function::connect",
        type="function",
        source_file="astropy/io/ascii/connect.py",
        start_line=20,
        end_line=35,
        text="def io_write(table, filename, **kwargs): return write(table, filename, **kwargs)",
        token_count=12,
        symbol="io_write",
        metadata={
            "defined_name": "io_write",
            "qualname": "io_write",
            "_direct_symbol_candidates": ["io_write"],
            "_raw_path_parts": ["astropy", "io", "ascii", "connect.py"],
        },
    )
    rst_context = ContextUnit(
        task_id="task",
        context_id="function::rst_init",
        type="function",
        source_file="astropy/io/ascii/rst.py",
        start_line=57,
        end_line=59,
        text="def __init__(self):\n    super().__init__(delimiter_pad=None, bookend=False)",
        token_count=12,
        symbol="RST.__init__",
        metadata={
            "defined_name": "__init__",
            "qualname": "RST.__init__",
            "_direct_symbol_candidates": ["rst.__init__", "__init__"],
            "_raw_path_parts": ["astropy", "io", "ascii", "rst.py"],
        },
    )
    rst_write_context = ContextUnit(
        task_id="task",
        context_id="function::rst_write",
        type="function",
        source_file="astropy/io/ascii/rst.py",
        start_line=61,
        end_line=64,
        text="def write(self, lines):\n    lines = super().write(lines)\n    return lines",
        token_count=14,
        symbol="RST.write",
        metadata={
            "defined_name": "write",
            "qualname": "RST.write",
            "_direct_symbol_candidates": ["rst.write", "write"],
            "_raw_path_parts": ["astropy", "io", "ascii", "rst.py"],
        },
    )
    annotate_issue_signals(
        issue,
        [stack_context, rst_context, rst_write_context],
        failing_tests=["astropy/io/ascii/tests/test_rst.py::test_rst_with_header_rows"],
    )

    result = EviRepairSelector(use_risk=True).select(
        issue,
        [stack_context, rst_context, rst_write_context],
        token_budget=200,
        top_k=2,
    )

    assert rst_context.metadata["exception_target_hit"] is True
    assert rst_context.metadata["failing_test_target_count"] == 1
    assert result.selected_contexts[0].source_file == "astropy/io/ascii/rst.py"
    assert result.metadata["phases"][rst_context.context_id] == ["exception_target"]
    assert result.selected_contexts[1].symbol == "RST.write"
    assert result.metadata["phases"][rst_write_context.context_id] == ["same_class_edit"]


def test_long_environment_dump_is_compacted_for_selection() -> None:
    issue = (
        "Error creating AxisGrid with non-default axis class\n"
        "Traceback (most recent call last):\n"
        '  File "/env/site-packages/mpl_toolkits/axes_grid1/axes_grid.py", line 27, in _tick_only\n'
        "TypeError: 'method' object is not subscriptable\n"
        "### Matplotlib version\n"
        + "\n".join(f"package_{i} 1.0.0 build channel" for i in range(500))
    )
    compact = compact_issue_text(issue, max_chars=900)
    assert "_tick_only" in compact
    assert "package_499" not in compact
    assert len(compact) < len(issue)


def test_stack_frame_matches_source_under_lib_prefix() -> None:
    context = ContextUnit(
        task_id="task",
        context_id="function::tick_only",
        type="function",
        source_file="lib/mpl_toolkits/axes_grid1/axes_grid.py",
        start_line=13,
        end_line=17,
        text="def _tick_only(ax, bottom_on, left_on): pass",
        token_count=8,
        symbol="_tick_only",
        metadata={
            "defined_name": "_tick_only",
            "qualname": "_tick_only",
            "_direct_symbol_candidates": ["_tick_only"],
            "_raw_path_parts": ["lib", "mpl_toolkits", "axes_grid1", "axes_grid.py"],
        },
    )
    annotate_issue_signals(
        'File "/env/site-packages/mpl_toolkits/axes_grid1/axes_grid.py", line 15, in _tick_only',
        [context],
    )
    assert context.metadata["stack_frame_hit"] is True
