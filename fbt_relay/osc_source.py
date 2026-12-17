"""OSC source: listen to SlimeVR's VRChat-OSC output (port 9100).

SlimeVR's VRCOSCHandler already emits VRChat-OSC-format messages:

    /tracking/trackers/<1..8>/position   (x, y, z)
    /tracking/trackers/<1..8>/rotation   (euler degrees, Unity order)
    /tracking/trackers/head/position
    /tracking/trackers/head/rotation

We take that stream, apply per-tracker calibration offsets and forward it to
VRChat (port 9000). No SteamVR driver, no synthetic devices.
"""
from __future__ import annotations

import socket
from typing import Dict, List, Tuple

from .osc import decode_packet


class SlimeVrOscSource:
    def __init__(self, host: str = "127.0.0.1", port: int = 9100) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.sock.setblocking(False)
        self.received = 0

    def poll(self) -> List[Tuple[str, list]]:
        out: List[Tuple[str, list]] = []
        while True:
            try:
                data, _ = self.sock.recvfrom(65535)
            except BlockingIOError:
                break
            except OSError:
                break
            self.received += 1
            try:
                out.extend(decode_packet(data))
            except Exception:
                continue
        return out

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass
