param(
    [string]$Python = "python",
    [string]$Iscc = "",
    [switch]$SkipExeBuild
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$version = (& $Python -c "import fbt_relay; print(fbt_relay.__version__)").Trim()
if ($LASTEXITCODE -ne 0 -or -not $version) {
    throw "Unable to read fbt_relay.__version__"
}
$parts = @([regex]::Matches($version, "\d+") | ForEach-Object { [int]$_.Value } | Select-Object -First 4)
while ($parts.Count -lt 4) {
    $parts += 0
}
$numericVersion = $parts -join "."
Write-Host "FBT Relay release version: $version"

$renderModelDir = Join-Path $root "driver\slimevr_takeover\resources\rendermodels\slimevr_tracker"
foreach ($renderModelFile in @(
    "slimevr_tracker.json",
    "slimevr_tracker.mtl",
    "slimevr_tracker.obj",
    "slimevr_tracker.png"
)) {
    if (-not (Test-Path -LiteralPath (Join-Path $renderModelDir $renderModelFile) -PathType Leaf)) {
        throw "Missing tracker render model file: $renderModelFile"
    }
}

if (-not $SkipExeBuild) {
    & (Join-Path $root "build.ps1") -Python $Python
}

if (-not $Iscc) {
    $candidates = @()
    if ($env:LOCALAPPDATA) {
        $candidates += (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    }
    $candidates += "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    $candidates += "C:\Program Files\Inno Setup 6\ISCC.exe"
    $command = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($command) {
        $candidates += $command.Source
    }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            $Iscc = $candidate
            break
        }
    }
}
if (-not $Iscc -or -not (Test-Path -LiteralPath $Iscc -PathType Leaf)) {
    throw "Inno Setup 6 was not found. Install it with: winget install JRSoftware.InnoSetup --scope user"
}

$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Path $dist -Force | Out-Null
$releaseRoot = Join-Path $root "build\release"
$portableName = "FBT_Relay-Portable-$version"
$portableDir = Join-Path $releaseRoot $portableName
if (Test-Path -LiteralPath $portableDir) {
    Remove-Item -LiteralPath $portableDir -Recurse -Force
}
New-Item -ItemType Directory -Path (Join-Path $portableDir "driver\slimevr_takeover\bin\win64") -Force | Out-Null

Copy-Item -LiteralPath (Join-Path $root "FBT_Relay.exe") -Destination $portableDir
Copy-Item -LiteralPath (Join-Path $root "driver\slimevr_takeover\bin\win64\driver_slimevr.dll") -Destination (Join-Path $portableDir "driver\slimevr_takeover\bin\win64")
$renderModelSource = Join-Path $root "driver\slimevr_takeover\resources\rendermodels\slimevr_tracker"
$renderModelDestination = Join-Path $portableDir "driver\slimevr_takeover\resources\rendermodels\slimevr_tracker"
New-Item -ItemType Directory -Path $renderModelDestination -Force | Out-Null
Copy-Item -Path (Join-Path $renderModelSource "*") -Destination $renderModelDestination -Force
$thirdPartyDestination = Join-Path $portableDir "third_party\slimevr"
New-Item -ItemType Directory -Path $thirdPartyDestination -Force | Out-Null
Copy-Item -Path (Join-Path $root "third_party\slimevr\*") -Destination $thirdPartyDestination -Force
$manropeDestination = Join-Path $portableDir "third_party\manrope"
New-Item -ItemType Directory -Path $manropeDestination -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $root "fbt_relay\assets\fonts\OFL.txt") -Destination $manropeDestination
Copy-Item -LiteralPath (Join-Path $root "LICENSE") -Destination $portableDir
Copy-Item -LiteralPath (Join-Path $root "driver\slimevr_takeover\LICENSE-MIT") -Destination (Join-Path $portableDir "driver\slimevr_takeover")
Copy-Item -LiteralPath (Join-Path $root "driver\slimevr_takeover\LICENSE-APACHE") -Destination (Join-Path $portableDir "driver\slimevr_takeover")
Copy-Item -LiteralPath (Join-Path $root "README.md") -Destination $portableDir
Copy-Item -LiteralPath (Join-Path $root "README.ru.md") -Destination $portableDir
Copy-Item -LiteralPath (Join-Path $root "fbt_relay_screenshot.png") -Destination $portableDir
New-Item -ItemType File -Path (Join-Path $portableDir "portable.flag") -Force | Out-Null
$portableReadme = @(
    "FBT Relay Portable $version",
    "",
    "Why FBT Relay? I used Standable for a long time and liked its automatic",
    "tracker alignment during VRChat calibration, but for my task it was",
    "overkill. So I vibe-coded my own tool that combines that alignment with",
    "manual position and rotation tuning for each tracker.",
    "",
    "1. Extract the whole folder to a permanent writable location.",
    "2. Run FBT_Relay.exe. On the first normal launch it replaces SlimeVR's",
    "   SteamVR driver with FBT Relay's fork, copies the tracker model and",
    "   registers the autostart entry for its current location. The original",
    "   SlimeVR driver is backed up.",
    "3. SteamVR, SlimeVR (with SteamVR tracker sharing) and VRChat are required.",
    "   Restart SteamVR after the first launch if it was already running.",
    "",
    "If you move the folder, open FBT_Relay.exe from the new location again.",
    "If SteamVR was not installed yet, run this after installing SteamVR:",
    "    FBT_Relay.exe install-integration",
    "",
    "To restore SlimeVR's original driver and remove the integration without",
    "deleting user settings:",
    "    FBT_Relay.exe remove-integration",
    "",
    "Detailed instructions: README.md (English) / README.ru.md (Russian)",
    ""
)
Set-Content -LiteralPath (Join-Path $portableDir "README-Portable.txt") -Value $portableReadme -Encoding UTF8

$portableZip = Join-Path $dist "FBT_Relay-Portable-$version.zip"
$oldErrorAction = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    & $Python (Join-Path $root "tools\make_portable_zip.py") $portableDir $portableZip
    $zipExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $oldErrorAction
}
if ($zipExit -ne 0) {
    throw "Portable ZIP creation failed with exit code $zipExit"
}

$installerLog = Join-Path $releaseRoot "iscc.log"
$oldErrorAction = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    & $Iscc "/DAppVersion=$version" "/DAppVersionNumeric=$numericVersion" (Join-Path $root "packaging\installer.iss") *> $installerLog
    $isccExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $oldErrorAction
}
if ($isccExit -ne 0) {
    Get-Content -LiteralPath $installerLog -Tail 80
    throw "Inno Setup compilation failed with exit code $isccExit"
}
Get-Content -LiteralPath $installerLog -Tail 6

$setupExe = Join-Path $dist "FBT_Relay-Setup-$version.exe"
$hashLines = @()
foreach ($artifact in @($setupExe, $portableZip)) {
    if (-not (Test-Path -LiteralPath $artifact -PathType Leaf)) {
        throw "Expected release artifact is missing: $artifact"
    }
    $hash = (Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant()
    $hashLines += "$hash  $([IO.Path]::GetFileName($artifact))"
}
Set-Content -LiteralPath (Join-Path $dist "SHA256SUMS.txt") -Value $hashLines -Encoding ascii

Write-Host ""
Write-Host "Release artifacts:"
Get-Item -LiteralPath $setupExe, $portableZip | Select-Object FullName, Length, LastWriteTime
