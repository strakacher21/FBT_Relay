# SlimeVR driver takeover

This directory contains a small fork of
[SlimeVR-OpenVR-Driver v6.0.0](https://github.com/SlimeVR/SlimeVR-OpenVR-Driver/tree/v6.0.0)
that applies FBT Relay's offsets directly to the original SlimeVR trackers.
There are no `fbtrelay://` proxy trackers on the live path.

## Why I built this

I started FBT Relay because I was missing the freedom to position each tracker on my own. I used Standable for a long time and liked how it automatically aligns trackers during VRChat calibration, but over time I realized it was overkill for my task: what I mostly needed from it was that alignment. So I decided to vibe-code my own tool that combines automatic alignment with manual position and rotation tuning for each tracker.

## What is changed

- `FbtOffsets.hpp`: reads `%APPDATA%\vrcal\custom_offsets.json` (same file the
  FBT Relay GUI writes) and applies positions/rotations inside
  `TrackerDevice::PositionMessage`, before the pose is sent back to SteamVR.
  It uses the same body-yaw basis and rotation order as the old bridge.
- `FbtOverrides.hpp`, `VRDriver.cpp`, `TrackerDevice.cpp`: keep the calibration
  path working.  During VRChat calibration the Python relay sends its synthetic
  T-pose over `\\.\pipe\fbtrelay`; the driver applies that matrix to the
  original `human://...` devices for up to 300 ms after the last frame, then
  automatically returns to the live SlimeVR stream.
- `VRDriver.cpp` still contains the upstream SlimeVR bridge that feeds HMD and
  controller poses back to SlimeVR server.

Only the files in `src/` are overrides; `tools/build_slimevr_takeover.ps1`
clones upstream v6.0.0 into `build/refs/` and copies these files over it.

## Tracker render model

`TrackerDevice::Activate` points `Prop_RenderModelName_String` at
`{slimevr}/rendermodels/slimevr_tracker`.  The files under `resources/rendermodels/`
are generated from the original SlimeVR `tracker.gltf` in
`third_party/slimevr/tracker.gltf` (SlimeVR Contributors, dual MIT/Apache-2.0;
see `third_party/slimevr/ATTRIBUTION.md` and the copied license files).

SteamVR loads OBJ/MTL/PNG render models, so the converter rotates the glTF mesh
by +90 degrees around X (the same orientation used by SlimeVR's GUI), then by
180 degrees around Y so the tracker faces forward in SteamVR, and scales its
0.1-unit coordinates to metres.  The original glTF has no image textures — its
material is a single purple `baseColorFactor`, which SteamVR would render flat.
The converter therefore bakes a soft three-light studio shading pass into a
1024×1024 PNG texture: normals are rasterised in UV space, with highlights,
lit sides and darker undersides that make the tracker readable.  To regenerate:

```powershell
python tools\convert_slimevr_tracker_model.py
```

The installer copies `resources/rendermodels/slimevr_tracker/` to
`SlimeVR\resources\rendermodels\`; the restore script removes it.

## Install / build

```powershell
.\tools\build_slimevr_takeover.ps1
.\tools\install_slimevr_takeover.ps1 -RestartSteamVR
```

The installer:

1. backs up the original `SlimeVR\bin\win64\driver_slimevr.dll` and
   `FBT_Relay.exe` to `%APPDATA%\vrcal\takeover_backup\`;
2. replaces the SlimeVR driver with the fork from `bin/win64/`;
3. unregisters the old `fbtrelay` driver from SteamVR (the fork must be the only
   consumer of `\\.\pipe\fbtrelay` now);
4. copies the newly built `FBT_Relay.exe` (its autostart passes `--takeover`).

Rollback:

```powershell
.\tools\restore_slimevr_takeover.ps1 -RestartSteamVR
```

SlimeVR application updates may overwrite its driver DLL; rerun the install
script after such an update.

## Notes

- The takeover driver only applies `custom_offsets.json` (the GUI offsets).
  The legacy profile offsets / optional `body_offsets.json` are not applied
  in the driver yet.
- The GUI **Offsets** switches are read from `settings.json`. A role with
  **Offsets** disabled keeps its original SlimeVR pose, stays visible, and is
  still present during calibration; FBT Relay simply does not apply offsets to
  it. The global **Apply offsets** switch disables offsets for every role.
- Tracker positions have a 1.5-second watchdog. If a tracker disappears from
  SlimeVR and stops sending poses, the driver marks its SteamVR device
  disconnected instead of leaving the avatar frozen at the last pose. Positions
  resume the device automatically; the next VRChat calibration excludes the
  missing tracker.
- If `fbtrelay` is registered by a future FBT Relay install or
  `install-integration`, remove it again with
  `vrpathreg removedriver <FBT Relay dir>\driver`; while takeover is installed
  `fbt_relay/steamvr_setup.py` skips that registration automatically.

## License

This directory is based on
[SlimeVR-OpenVR-Driver v6.0.0](https://github.com/SlimeVR/SlimeVR-OpenVR-Driver/tree/v6.0.0),
dual-licensed under MIT or Apache-2.0. See `LICENSE-MIT` and `LICENSE-APACHE`
in this directory.
