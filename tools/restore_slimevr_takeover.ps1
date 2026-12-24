param(
    [switch]$RestartSteamVR
)

$ErrorActionPreference = "Stop"
$backupDir = Join-Path $env:APPDATA "vrcal\takeover_backup"
$stateFile = Join-Path $backupDir "state.json"
if (-not (Test-Path $stateFile)) { throw "No takeover backup found at $backupDir" }
$state = Get-Content $stateFile -Raw | ConvertFrom-Json

if (Get-Process "vrserver" -ErrorAction SilentlyContinue) {
    if (-not $RestartSteamVR) {
        throw "SteamVR is running. Close it first or pass -RestartSteamVR."
    }
    Get-Process "vrserver", "vrmonitor", "vrcompositor", "vrdashboard", "vrwebhelper" -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 2
    Get-Process "FBT_Relay" -ErrorAction SilentlyContinue | Stop-Process -Force
    $deadline = (Get-Date).AddSeconds(15)
    while (((Get-Process "vrserver", "FBT_Relay" -ErrorAction SilentlyContinue) -ne $null) -and (Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 200
    }
}

Copy-Item (Join-Path $backupDir "driver_slimevr.dll") $state.driver_path -Force
Copy-Item (Join-Path $backupDir "FBT_Relay.exe") $state.fbt_exe -Force
Write-Output "Restored original SlimeVR driver: $($state.driver_path)"
Write-Output "Restored FBT Relay:               $($state.fbt_exe)"
$renderModelDir = "$($state.render_model_dir)"
if ($renderModelDir -and ((Split-Path -Leaf $renderModelDir) -eq "slimevr_tracker") -and (Test-Path $renderModelDir)) {
    Remove-Item $renderModelDir -Recurse -Force
    Write-Output "Removed takeover render model:    $renderModelDir"
}

$vrpathFile = Join-Path $env:LOCALAPPDATA "openvr\openvrpaths.vrpath"
$vrpaths = Get-Content $vrpathFile -Raw | ConvertFrom-Json
$vrpathreg = Join-Path $vrpaths.runtime[0] "bin\win64\vrpathreg.exe"
$fbtDriverDir = "$($state.fbt_driver_dir)"
if ($fbtDriverDir -and (Test-Path $vrpathreg)) {
    $registered = @($vrpaths.external_drivers) -contains $fbtDriverDir
    if (-not $registered) {
        & $vrpathreg adddriver $fbtDriverDir | Out-Null
    }
}

if ($RestartSteamVR) {
    $vrstartup = Join-Path $vrpaths.runtime[0] "bin\win64\vrstartup.exe"
    if (-not (Test-Path $vrstartup)) { throw "vrstartup.exe not found at $vrstartup" }
    Start-Process -FilePath $vrstartup -WorkingDirectory (Split-Path -Parent $vrstartup) -WindowStyle Hidden
    Write-Output "Restarted SteamVR."
}
