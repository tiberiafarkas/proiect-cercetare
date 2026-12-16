param(
    [string]$Template = "$env:LOCALAPPDATA/cuebind/springer-template/sn-article-template",
    [string]$Tectonic = "$env:LOCALAPPDATA/cuebind/tectonic/tectonic.exe"
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$stage = Join-Path ([IO.Path]::GetTempPath()) "cuebind-paper-$([guid]::NewGuid())"
$figures = @(
    (Join-Path $root 'experiments/runs/figures/fig_overview.png')
    (Join-Path $root 'experiments/runs/figures/fig_coverage_iou.png')
    (Join-Path $root 'experiments/runs/figures/fig_e3_example.png')
    (Join-Path $root 'experiments/runs/human/fig_human_vs_models.png')
    (Join-Path $root 'experiments/runs/figures/fig_sroie_removal.png')
)
$compiler = (Get-Command $Tectonic -CommandType Application).Source

New-Item -ItemType Directory -Path "$stage/figures" | Out-Null
try {
    Copy-Item -LiteralPath @(
        "$Template/sn-jnl.cls"
        "$Template/bst/sn-mathphys-num.bst"
        "$PSScriptRoot/article.tex"
        "$PSScriptRoot/references.bib"
    ) -Destination $stage
    Copy-Item -LiteralPath $figures -Destination "$stage/figures"

    Push-Location $stage
    try {
        & $compiler --keep-logs article.tex
        if ($LASTEXITCODE -ne 0) { throw "Tectonic failed with exit code $LASTEXITCODE" }
        if (Select-String -LiteralPath 'article.log','article.blg' -Pattern 'undefined (citations|references)|^I couldn.t open|^Warning--I didn.t find') {
            throw 'There are unresolved citations or references.'
        }
        Copy-Item -LiteralPath 'article.pdf' -Destination "$PSScriptRoot/article.pdf" -Force
    }
    finally { Pop-Location }
}
finally { Remove-Item -LiteralPath $stage -Recurse -Force }