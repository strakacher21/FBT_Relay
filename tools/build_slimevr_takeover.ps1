param(
    [string]$SourceDir = "",
    [string]$BuildDir = "",
    [string]$CMake = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$overrideDir = Join-Path $root "driver\slimevr_takeover\src"
if (-not $SourceDir) {
    $SourceDir = Join-Path $root "build\refs\SlimeVR-OpenVR-Driver"
}
if (-not $BuildDir) {
    $BuildDir = Join-Path $root "build\refs\slimevr-test-build"
}

if (-not (Test-Path (Join-Path $SourceDir "CMakeLists.txt"))) {
    git clone --depth 1 --branch v6.0.0 https://github.com/SlimeVR/SlimeVR-OpenVR-Driver.git $SourceDir
}
git -C $SourceDir submodule update --init --recursive

if (-not (Test-Path (Join-Path $SourceDir "libraries\openvr\headers\openvr_driver.h"))) {
    throw "OpenVR submodule is missing in $SourceDir"
}

# Apply the FBT Relay takeover overrides on top of upstream v6.0.0.
Get-ChildItem $overrideDir -File | ForEach-Object {
    Copy-Item $_.FullName (Join-Path $SourceDir "src\$($_.Name)") -Force
}

if (-not $CMake) {
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    if (Test-Path $vswhere) {
        $instances = & $vswhere -all -products * -format json | ConvertFrom-Json
        foreach ($instance in $instances) {
            $candidate = Join-Path $instance.installationPath "Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
            if (Test-Path $candidate) {
                $CMake = $candidate
                break
            }
        }
    }
}
if (-not $CMake -or -not (Test-Path $CMake)) {
    throw "cmake.exe not found. Pass -CMake <path>."
}

if (-not (Test-Path (Join-Path $BuildDir "CMakeCache.txt"))) {
    & $CMake -S $SourceDir -B $BuildDir -G "Visual Studio 17 2022" -A x64 -DSLIMEVR_BUILD_TESTS=OFF
    if ($LASTEXITCODE -ne 0) {
        throw "SlimeVR driver CMake configure failed"
    }
}

& $CMake --build $BuildDir --config Release -- /m
if ($LASTEXITCODE -ne 0) {
    throw "SlimeVR driver build failed"
}

$built = Join-Path $BuildDir "Release\SlimeVR-OpenVR-Driver.dll"
$output = Join-Path $root "driver\slimevr_takeover\bin\win64\driver_slimevr.dll"
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item $built $output -Force
Get-Item $output | Select-Object FullName, Length, LastWriteTime
