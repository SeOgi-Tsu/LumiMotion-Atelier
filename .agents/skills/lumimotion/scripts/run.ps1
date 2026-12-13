# Windows shim, arguments go to the CLI unchanged. Never put credentials in argv.
$ErrorActionPreference = "Stop"
$skill = Split-Path -Parent $PSScriptRoot
$base = Join-Path $skill 'app'
if (-not (Test-Path -LiteralPath (Join-Path $base 'studio.py'))) {
    $base = (Get-Item -LiteralPath $skill).Parent.Parent.Parent.FullName
}
$entry = Join-Path $base 'studio.py'
$exe = Join-Path $base 'runtime\python.exe'
$setup = Join-Path $base 'tools\bootstrap.ps1'
if (-not (Test-Path -LiteralPath $entry)) { throw 'Open the full repository or extract the standalone lumimotion skill.' }
if (-not (Test-Path -LiteralPath (Join-Path $base 'runtime\.complete'))) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $setup | Out-Host
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
& $exe -B -X utf8 $entry @args
exit $LASTEXITCODE
