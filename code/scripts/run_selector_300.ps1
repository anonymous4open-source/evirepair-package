param(
    [string]$Python = "python",
    [string]$Tasks = "data\real\swebench_lite_300.jsonl",
    [string]$Output = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines",
    [int]$TokenBudget = 2400,
    [int]$TopK = 10,
    [switch]$NoSkipCompleted
)

$RunArgs = @(
    "-m", "evirepair.experiments.run_context_quality",
    "--tasks", $Tasks,
    "--output", $Output,
    "--noise", "clean", "combined",
    "--methods",
    "all_context",
    "bm25",
    "tfidf",
    "issue_coverage",
    "bm25_structural",
    "evirepair",
    "evirepair_wo_risk",
    "oracle",
    "--token-budget", "$TokenBudget",
    "--top-k", "$TopK"
)

if (-not $NoSkipCompleted) {
    $RunArgs += "--skip-completed"
}

& $Python @RunArgs
