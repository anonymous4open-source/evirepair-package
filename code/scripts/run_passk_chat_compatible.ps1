param(
    [string]$Python = "python",
    [string]$Prompts = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_prompts.clean.open_baselines.jsonl",
    [string]$Output = "outputs\swebench_lite_300_context_quality_v2_optimized_expanded_baselines\repair_passk.clean.jsonl",
    [string]$BaseUrl = "http://127.0.0.1:1234/v1",
    [string]$Provider = "lmstudio",
    [string]$Model = "",
    [string]$ApiKeyEnv = "",
    [double]$Temperature = 0.2,
    [int]$MaxTokens = 2048,
    [int]$SamplesPerPrompt = 5,
    [int]$Limit = 0,
    [string]$ExtraBodyJson = "",
    [ValidateSet("", "disabled", "enabled")]
    [string]$DeepSeekThinking = "",
    [ValidateSet("", "low", "medium", "high")]
    [string]$ReasoningEffort = "",
    [string[]]$Methods = @("evirepair", "bm25_structural", "bm25", "tfidf"),
    [string[]]$Noise = @("clean"),
    [switch]$QwenNoThink,
    [switch]$Resume
)

$argsList = @(
    "-m", "evirepair.experiments.run_chat_compatible_passk",
    "--prompts", $Prompts,
    "--output", $Output,
    "--base-url", $BaseUrl,
    "--provider", $Provider,
    "--temperature", "$Temperature",
    "--max-tokens", "$MaxTokens",
    "--samples-per-prompt", "$SamplesPerPrompt",
    "--methods"
) + $Methods + @("--noise") + $Noise

if ($Model) {
    $argsList += @("--model", $Model)
}
if ($ApiKeyEnv) {
    $argsList += @("--api-key-env", $ApiKeyEnv)
}
if ($Limit -gt 0) {
    $argsList += @("--limit", "$Limit")
}
if ($ExtraBodyJson) {
    $argsList += @("--extra-body-json", $ExtraBodyJson)
}
if ($DeepSeekThinking) {
    $argsList += @("--deepseek-thinking", $DeepSeekThinking)
}
if ($ReasoningEffort) {
    $argsList += @("--reasoning-effort", $ReasoningEffort)
}
if ($QwenNoThink) {
    $argsList += "--qwen-no-think"
}
if ($Resume) {
    $argsList += "--resume"
}

& $Python @argsList
