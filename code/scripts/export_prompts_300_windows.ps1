param(
    [string]$Python = "python",
    [string]$RunLogDir = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines",
    [ValidateSet("clean", "combined")]
    [string]$Noise = "clean",
    [string]$Output = "",
    [int]$FileWindowRadius = 80,
    [int]$MaxWindowFiles = 3
)

if ($Output -eq "") {
    $Output = Join-Path $RunLogDir ("repair_prompts." + $Noise + ".open_baselines.windows.jsonl")
}

& $Python -m evirepair.experiments.export_repair_prompts `
    --run-log-dir $RunLogDir `
    --output $Output `
    --methods all_context bm25 tfidf issue_coverage bm25_structural evirepair evirepair_wo_risk `
    --noise $Noise `
    --include-file-windows `
    --file-window-radius $FileWindowRadius `
    --max-window-files $MaxWindowFiles
