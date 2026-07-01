param(
    [string]$KeyFile = "",
    [string]$Prompts = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_prompts.clean.pilot_windows.jsonl",
    [string]$SeedOutput = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_passk.clean.deepseek_v4_pro.windows_50_t0.jsonl",
    [string]$Output = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_passk.clean.deepseek_v4_pro.windows_300_t0.jsonl",
    [string]$EvalDir = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_passk_eval.deepseek_v4_pro_windows_300_t0",
    [int]$Limit = 1200
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $Output) -and (Test-Path $SeedOutput)) {
    Copy-Item $SeedOutput $Output
}

$oldKey = $env:DEEPSEEK_API_KEY
$loadedFromFile = $false

try {
    if ([string]::IsNullOrWhiteSpace($env:DEEPSEEK_API_KEY)) {
        if ([string]::IsNullOrWhiteSpace($KeyFile) -or -not (Test-Path $KeyFile)) {
            throw "Missing DeepSeek key. Set DEEPSEEK_API_KEY or pass -KeyFile with a local key file."
        }

        $env:DEEPSEEK_API_KEY = (Get-Content $KeyFile -Raw).Trim()
        $loadedFromFile = $true
    }

    if ([string]::IsNullOrWhiteSpace($env:DEEPSEEK_API_KEY)) {
        throw "DeepSeek key is empty."
    }

    & "$PSScriptRoot\run_passk_deepseek.ps1" `
        -Prompts $Prompts `
        -Output $Output `
        -Model "deepseek-v4-pro" `
        -Limit $Limit `
        -SamplesPerPrompt 1 `
        -Temperature 0 `
        -Methods evirepair,bm25_structural,bm25,tfidf `
        -Resume

    & "$PSScriptRoot\evaluate_passk.ps1" `
        -Samples $Output `
        -Tasks "data\real\swebench_lite_300.jsonl" `
        -OutputDir $EvalDir `
        -CheckApply `
        -EmitSwebenchPredictions
}
finally {
    if ($loadedFromFile) {
        if ([string]::IsNullOrWhiteSpace($oldKey)) {
            Remove-Item Env:\DEEPSEEK_API_KEY -ErrorAction SilentlyContinue
        }
        else {
            $env:DEEPSEEK_API_KEY = $oldKey
        }
    }
}
