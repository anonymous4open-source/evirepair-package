param(
    [string]$Prompts = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_prompts.clean.open_baselines.jsonl",
    [string]$Output = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_passk.clean.deepseek_v4_flash.jsonl",
    [string]$Model = "deepseek-v4-flash",
    [string]$ApiKeyEnv = "DEEPSEEK_API_KEY",
    [double]$Temperature = 0.2,
    [int]$MaxTokens = 2048,
    [int]$SamplesPerPrompt = 5,
    [int]$Limit = 0,
    [string[]]$Methods = @("evirepair", "bm25_structural", "bm25", "tfidf", "issue_coverage", "all_context", "evirepair_wo_risk"),
    [string[]]$Noise = @("clean"),
    [switch]$EnableThinking,
    [switch]$Resume
)

$params = @{
    Prompts = $Prompts
    Output = $Output
    BaseUrl = "https://api.deepseek.com"
    Provider = "deepseek"
    Model = $Model
    ApiKeyEnv = $ApiKeyEnv
    Temperature = $Temperature
    MaxTokens = $MaxTokens
    SamplesPerPrompt = $SamplesPerPrompt
    DeepSeekThinking = "disabled"
    Methods = $Methods
    Noise = $Noise
}

if ($EnableThinking) {
    $params.DeepSeekThinking = "enabled"
    $params.ReasoningEffort = "high"
}

if ($Limit -gt 0) {
    $params.Limit = $Limit
}
if ($Resume) {
    $params.Resume = $true
}

& "$PSScriptRoot\run_passk_chat_compatible.ps1" @params
