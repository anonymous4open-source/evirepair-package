param(
    [string]$Python = "python",
    [string]$Tasks = "data\real\swebench_lite_300.jsonl",
    [string]$Output = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines",
    [int]$TokenBudget = 2400,
    [int]$TopK = 10
)

$TaskIds = @(& $Python scripts\remaining_task_ids.py $Tasks $Output | Where-Object { $_ -ne "" })

if ($TaskIds.Count -eq 0) {
    Write-Output "No remaining task ids."
    exit 0
}

Write-Output ("Remaining task ids: " + $TaskIds.Count)

& $Python -m evirepair.experiments.run_context_quality `
    --tasks $Tasks `
    --output $Output `
    --task-ids $TaskIds `
    --noise clean combined `
    --methods all_context bm25 tfidf issue_coverage bm25_structural evirepair evirepair_wo_risk oracle `
    --token-budget $TokenBudget `
    --top-k $TopK `
    --skip-completed
