param(
    [string]$Python = "python",
    [string]$InputDir = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines",
    [string]$Output = ""
)

$RunArgs = @(
    "-m", "evirepair.experiments.summarize_context_logs",
    "--input", $InputDir
)

if ($Output -ne "") {
    $RunArgs += @("--output", $Output)
}

& $Python @RunArgs
