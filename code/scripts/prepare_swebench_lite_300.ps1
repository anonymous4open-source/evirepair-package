param(
    [string]$Python = "python",
    [string]$Output = "data\real\swebench_lite_300.jsonl",
    [switch]$Fetch
)

$RepoArgs = @(
    "astropy/astropy",
    "django/django",
    "matplotlib/matplotlib",
    "mwaskom/seaborn",
    "pallets/flask",
    "psf/requests",
    "pydata/xarray",
    "pylint-dev/pylint",
    "pytest-dev/pytest",
    "scikit-learn/scikit-learn",
    "sphinx-doc/sphinx",
    "sympy/sympy"
)

$RunArgs = @(
    "-m", "evirepair.data.prepare_swebench_lite",
    "--repos"
) + $RepoArgs + @(
    "--output", $Output,
    "--clone-filter", "blob:none"
)

if (-not $Fetch) {
    $RunArgs += "--skip-fetch"
}

& $Python @RunArgs
