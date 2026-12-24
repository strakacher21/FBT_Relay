param(
    [string]$SlimeVRDir = "",
    [switch]$RestartSteamVR
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$newDll = Join-Path $root "driver\slimevr_takeover\bin\win64\driver_slimevr.dll"
$newExe = Join-Path $root "FBT_Relay.exe"
if (-not (Test-Path $newDll)) { throw "Missing $newDll; run tools\build_slimevr_takeover.ps1 first." }
if (-not (Test-Path $newExe)) { throw "Missing $newExe; run build.ps1 first." }

$vrpathFile = Join-Path $env:LOCALAPPDATA "openvr\openvrpaths.vrpath"
$vrpaths = Get-Content $vrpathFile -Raw | ConvertFrom-Json
$runtime = $vrpaths.runtime[0]
$steamVrDir = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $runtime))

function Stop-SteamVrProcesses {
    $names = @("vrserver", "vrmonitor", "vrcompositor", "vrdashboard", "vrwebhelper")
    Get-Process $names -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 2
    # The autostart supervisor normally stops itself when vrserver goes away;
    # kill the remaining FBT Relay processes now so the new executable is used
    # on the next SteamVR launch.
    Get-Process "FBT_Relay" -ErrorAction SilentlyContinue | Stop-Process -Force
    $deadline = (Get-Date).AddSeconds(15)
    while (((Get-Process "vrserver", "FBT_Relay" -ErrorAction SilentlyContinue) -ne $null) -and (Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 200
    }
}

if (Get-Process "vrserver" -ErrorAction SilentlyContinue) {
    if (-not $RestartSteamVR) {
        throw "SteamVR is running. Close it first or pass -RestartSteamVR."
    }
    Stop-SteamVrProcesses
}

if (-not $SlimeVRDir) {
    $candidates = @()
    if ($vrpaths.external_drivers) {
        foreach ($external in $vrpaths.external_drivers) {
            $candidates += (Join-Path $external "bin\win64\driver_slimevr.dll")
            $candidates += (Join-Path $external "driver_slimevr.dll")
        }
    }
    $candidates += (Join-Path $steamVrDir "steamapps\common\SlimeVR\bin\win64\driver_slimevr.dll")
    $driverPath = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($driverPath) { $SlimeVRDir = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $driverPath)) }
} else {
    $driverPath = Join-Path $SlimeVRDir "bin\win64\driver_slimevr.dll"
}
if (-not $driverPath -or -not (Test-Path $driverPath)) {
    throw "Could not find SlimeVR's SteamVR driver (bin\win64\driver_slimevr.dll). Pass -SlimeVRDir."
}

$manifestPath = Join-Path $env:APPDATA "vrcal\fbtrelay.vrmanifest"
$fbtExe = Join-Path $root "FBT_Relay.exe"
if (Test-Path $manifestPath) {
    $manifest = Get-Content $manifestPath -Raw | ConvertFrom-Json
    $installedExe = $manifest.applications[0].binary_path_windows
    if ($installedExe) { $fbtExe = $installedExe }
}
$fbtDriverDir = Join-Path (Split-Path -Parent $fbtExe) "driver"
$slimeRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $driverPath))
$renderModelDest = Join-Path $slimeRoot "resources\rendermodels\slimevr_tracker"

$backupDir = Join-Path $env:APPDATA "vrcal\takeover_backup"
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null

# Never overwrite an existing backup: it is the pristine SlimeVR driver and
# the pre-takeover FBT Relay binary used by restore_slimevr_takeover.ps1.
if (-not (Test-Path (Join-Path $backupDir "driver_slimevr.dll"))) {
    Copy-Item $driverPath (Join-Path $backupDir "driver_slimevr.dll") -Force
}
if (-not (Test-Path (Join-Path $backupDir "FBT_Relay.exe"))) {
    Copy-Item $fbtExe (Join-Path $backupDir "FBT_Relay.exe") -Force
}
@{
    driver_path = $driverPath
    fbt_exe = $fbtExe
    fbt_driver_dir = $fbtDriverDir
    render_model_dir = $renderModelDest
    installed_at = (Get-Date).ToString("o")
} | ConvertTo-Json | Set-Content (Join-Path $backupDir "state.json") -Encoding UTF8

# The live path must not have a second fbtrelay:// driver consuming the
# synthetic-T-pose pipe.  The forked SlimeVR driver applies calibration
# overrides to the original human:// trackers itself.
$vrpathreg = Join-Path $runtime "bin\win64\vrpathreg.exe"
if (Test-Path $vrpathreg) {
    & $vrpathreg removedriver $fbtDriverDir | Out-Null
}

Copy-Item $newDll $driverPath -Force
if ((Get-FileHash $newExe).Hash -ne (Get-FileHash $fbtExe).Hash) {
    Copy-Item $newExe $fbtExe -Force
}
$renderModelSource = Join-Path $root "driver\slimevr_takeover\resources\rendermodels\slimevr_tracker"
if (Test-Path $renderModelSource) {
    New-Item -ItemType Directory -Path $renderModelDest -Force | Out-Null
    Copy-Item (Join-Path $renderModelSource "*") $renderModelDest -Force
}
Write-Output "Installed takeover driver: $driverPath"
Write-Output "Installed FBT Relay:        $fbtExe"
Write-Output "Installed render model:     $renderModelDest"
Write-Output "Backup:                     $backupDir"

if ($RestartSteamVR) {
    $vrstartup = Join-Path $runtime "bin\win64\vrstartup.exe"
    if (-not (Test-Path $vrstartup)) { throw "vrstartup.exe not found at $vrstartup" }
    Start-Process -FilePath $vrstartup -WorkingDirectory (Split-Path -Parent $vrstartup) -WindowStyle Hidden
    Write-Output "Restarted SteamVR."
}
