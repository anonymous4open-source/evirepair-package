param(
    [string]$Python = "python",
    [string[]]$Samples = @("outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_passk.clean.jsonl"),
    [string]$Tasks = "data\real\swebench_lite_300.jsonl",
    [string]$OutputDir = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_passk_eval",
    [int[]]$KValues = @(1, 5),
    [switch]$CheckApply,
    [switch]$EmitSwebenchPredictions,
    [string[]]$ValidationResults = @()
)

$argsList = @(
    "-m", "evirepair.experiments.evaluate_repair_passk",
    "--samples"
) + $Samples + @(
    "--tasks", $Tasks,
    "--output-dir", $OutputDir,
    "--k-values"
) + ($KValues | ForEach-Object { "$_" })

if ($CheckApply) {
    $argsList += "--check-apply"
}
if ($EmitSwebenchPredictions) {
    $argsList += "--emit-swebench-predictions"
}
if ($ValidationResults.Count -gt 0) {
    $argsList += "--validation-results"
    $argsList += $ValidationResults
}

& $Python @argsList
