param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$oldErrorAction = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $Python -c "import PyInstaller" 2>$null
$hasPyInstaller = $LASTEXITCODE -eq 0
$ErrorActionPreference = $oldErrorAction
if (-not $hasPyInstaller) {
    throw "PyInstaller не установлен. Выполните: $Python -m pip install -r requirements-build.txt"
}

$workPath = Join-Path $root "build\pyinstaller"
New-Item -ItemType Directory -Path $workPath -Force | Out-Null
$buildLog = Join-Path $workPath "build.log"
$oldErrorAction = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    & $Python -m PyInstaller --noconfirm --clean --distpath $root --workpath $workPath "$root\FBT_Relay.spec" *> $buildLog
    $buildExitCode = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $oldErrorAction
}
if ($buildExitCode -ne 0) {
    Get-Content -LiteralPath $buildLog -Tail 80
    throw "Сборка PyInstaller завершилась с кодом $buildExitCode"
}
Get-Content -LiteralPath $buildLog -Tail 6

$exe = Join-Path $root "FBT_Relay.exe"
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
    throw "После сборки не найден $exe"
}

Get-Item -LiteralPath $exe | Select-Object FullName, Length, LastWriteTime
