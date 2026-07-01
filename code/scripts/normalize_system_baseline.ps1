param(
    [string]$Python = "python",
    [string]$InputArtifact,
    [string]$Output,
    [string]$Baseline,
    [string]$Model = "",
    [string]$Provider = "system-baseline",
    [string]$Noise = "clean",
    [int]$SampleIndex = 1,
    [string[]]$ValidationResults = @()
)

if (-not $InputArtifact) {
    throw "InputArtifact is required."
}
if (-not $Output) {
    throw "Output is required."
}
if (-not $Baseline) {
    throw "Baseline is required."
}

$argsList = @(
    "-m", "evirepair.experiments.normalize_system_baseline_results",
    "--input", $InputArtifact,
    "--output", $Output,
    "--baseline", $Baseline,
    "--provider", $Provider,
    "--noise", $Noise,
    "--sample-index", "$SampleIndex"
)

if ($Model) {
    $argsList += @("--model", $Model)
}
if ($ValidationResults.Count -gt 0) {
    $argsList += "--validation-results"
    $argsList += $ValidationResults
}

& $Python @argsList
