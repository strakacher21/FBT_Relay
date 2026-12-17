"""OpenVR (SteamVR) device access: enumerate devices and read poses.

We run as a background OpenVR application: no driver, no virtual devices in
SteamVR. We only *read* the real trackers that SlimeVR publishes.

Note: pyopenvr exposes camelCase method names (getTrackedDeviceClass, ...).
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import openvr

from .math3d import mat34_to_quat, quat_to_euler_deg
from .roles import role_from_controller_type, role_from_serial


@dataclass
class Device:
    index: int
    role: str
    controller_type: str
    serial: str
    model: str
    tracking_system: str = ""
    position: tuple = (0.0, 0.0, 0.0)
    rotation_euler: tuple = (0.0, 0.0, 0.0)  # degrees, Unity order
    matrix: tuple = ()  # raw 3x4 OpenVR matrix (12 floats)
    valid: bool = False

    @property
    def is_slimevr(self) -> bool:
        """True for the real SlimeVR tracker (not a Standable/Vive proxy)."""
        return (
            self.controller_type.startswith("slimevr")
            or self.serial.startswith("human://")
            or "slimevr" in self.tracking_system.lower()
        )


class OpenVrSource:
    def __init__(self, universe: int = openvr.TrackingUniverseStanding) -> None:
        self.universe = universe
        self.system: Optional[openvr.IVRSystem] = None
        self._poses = (openvr.TrackedDevicePose_t * openvr.k_unMaxTrackedDeviceCount)()
        self._devices: List[Device] = []
        self._device_refresh_at = 0.0

    def connect(self) -> None:
        self.system = openvr.init(openvr.VRApplication_Background)
        if not self.system:
            raise RuntimeError("OpenVR init failed (is SteamVR running?)")

    def disconnect(self) -> None:
        try:
            openvr.shutdown()
        except Exception:
            pass
        self.system = None

    def _str_prop(self, index: int, prop) -> str:
        try:
            return self.system.getStringTrackedDeviceProperty(index, prop) or ""
        except Exception:
            return ""

    def refresh_devices(self, force: bool = False) -> List[Device]:
        """Enumerate devices (roles are read from controller type / role hint)."""
        if self.system is None:
            return []
        now = time.monotonic()
        if not force and now < self._device_refresh_at and self._devices:
            return self._devices

        devices: List[Device] = []
        for index in range(openvr.k_unMaxTrackedDeviceCount):
            try:
                device_class = self.system.getTrackedDeviceClass(index)
            except Exception:
                continue
            if device_class == openvr.TrackedDeviceClass_Invalid:
                continue
            controller_type = self._str_prop(index, openvr.Prop_ControllerType_String)
            serial = self._str_prop(index, openvr.Prop_SerialNumber_String)
            model = self._str_prop(index, openvr.Prop_ModelNumber_String)
            tracking_system = self._str_prop(index, openvr.Prop_TrackingSystemName_String)

            role = role_from_controller_type(controller_type) or ""
            if not role:
                role = role_from_serial(serial) or ""
            if not role:
                if device_class == openvr.TrackedDeviceClass_HMD:
                    role = "HMD"
                elif device_class == openvr.TrackedDeviceClass_Controller:
                    hint = self.system.getInt32TrackedDeviceProperty(
                        index, openvr.Prop_ControllerRoleHint_Int32
                    )
                    if hint == openvr.TrackedControllerRole_LeftHand:
                        role = "LEFT_HAND"
                    elif hint == openvr.TrackedControllerRole_RightHand:
                        role = "RIGHT_HAND"
            if not role:
                continue

            devices.append(
                Device(
                    index=index,
                    role=role,
                    controller_type=controller_type,
                    serial=serial,
                    model=model,
                    tracking_system=tracking_system,
                )
            )
        self._devices = devices
        self._device_refresh_at = now + 2.0
        return devices

    def best_devices(self, force: bool = False) -> Dict[str, "Device"]:
        """Role -> device, preferring the real SlimeVR tracker over proxies
        (Standable also publishes vive_tracker_* devices with the same roles)."""
        best: Dict[str, Device] = {}
        for device in self.refresh_devices(force):
            current = best.get(device.role)
            if current is None:
                best[device.role] = device
            elif device.is_slimevr and not current.is_slimevr:
                best[device.role] = device
        return best

    def update_poses(self) -> Dict[str, Device]:
        """Read current poses and return role -> Device for valid tracked roles."""
        if self.system is None:
            return {}
        self.system.getDeviceToAbsoluteTrackingPose(self.universe, 0.0, self._poses)

        result: Dict[str, Device] = {}
        for role, device in self.best_devices().items():
            pose = self._poses[device.index]
            if not pose.bPoseIsValid:
                continue
            matrix = pose.mDeviceToAbsoluteTracking.m
            position = (matrix[0][3], matrix[1][3], matrix[2][3])
            quat = mat34_to_quat(matrix)
            device.position = position
            device.rotation_euler = quat_to_euler_deg(quat)
            device.matrix = tuple(matrix[r][c] for r in range(3) for c in range(4))
            device.valid = True
            result[role] = device
        return result
