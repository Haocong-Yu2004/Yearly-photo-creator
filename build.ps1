param(
    [string]$Python = 'C:\Program Files\Python310\python.exe',
    [switch]$SkipTests,
    [switch]$SkipArchive
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root

if (-not $SkipTests) {
    $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
    & $Python -m pytest tests -q
    if ($LASTEXITCODE -ne 0) { throw 'Python tests failed.' }
}

Push-Location -LiteralPath (Join-Path $root 'frontend')
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw 'npm ci failed.' }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
}
finally {
    Pop-Location
}

& $Python -m PyInstaller --noconfirm --clean (Join-Path $root 'YearlyPhoto.spec')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }

if (-not $SkipArchive) {
    $dist = Join-Path $root 'dist'
    $target = Join-Path $dist 'YearlyPhoto-Windows-x64.zip'
    Remove-Item -LiteralPath $target -ErrorAction SilentlyContinue
    Compress-Archive -LiteralPath (Join-Path $dist 'YearlyPhoto') -DestinationPath $target -CompressionLevel Optimal
}

Write-Host "Built: $(Join-Path $root 'dist\YearlyPhoto\YearlyPhoto.exe')"
