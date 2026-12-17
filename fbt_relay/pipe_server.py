r"""Named pipe server for the FBT Relay OpenVR driver.

The driver (driver_fbtrelay.dll) connects to \\.\pipe\fbtrelay and reads fixed-size
frames: header {magic, count} followed by count * {index, valid, m[12]}.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import struct
import threading
from typing import Sequence, Tuple

PIPE_NAME = r"\\.\pipe\fbtrelay"
MAGIC = 0x46425452
TRACKER_COUNT = 8
ERROR_PIPE_CONNECTED = 535

k32 = ctypes.WinDLL("kernel32", use_last_error=True)

PIPE_ACCESS_OUTBOUND = 0x00000002
PIPE_TYPE_BYTE = 0x00000000
PIPE_WAIT = 0x00000000
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value


class PipeServer:
    def __init__(self, name: str = PIPE_NAME) -> None:
        self.name = name
        self.handle = None
        self.connected = False
        self._thread: threading.Thread | None = None

    def create(self) -> None:
        k32.CreateNamedPipeW.restype = wintypes.HANDLE
        self.handle = k32.CreateNamedPipeW(
            self.name,
            PIPE_ACCESS_OUTBOUND,
            PIPE_TYPE_BYTE | PIPE_WAIT,
            1,
            1 << 16,
            1 << 16,
            0,
            None,
        )
        if self.handle == INVALID_HANDLE_VALUE:
            raise OSError(ctypes.get_last_error(), "CreateNamedPipeW failed")
        self.connected = False
        self._thread = threading.Thread(target=self._connect_loop, daemon=True)
        self._thread.start()

    def _connect_loop(self) -> None:
        while self.handle is not None and not self.connected:
            ok = k32.ConnectNamedPipe(self.handle, None)
            if ok:
                self.connected = True
                return
            err = ctypes.get_last_error()
            if err == ERROR_PIPE_CONNECTED:
                self.connected = True
                return
            # client not there yet (ERROR_PIPE_LISTENING / broken pipe) - retry
            threading.Event().wait(0.3)

    def connect(self, timeout: float = 1.0) -> bool:
        if self.handle is None:
            self.create()
        end = __import__("time").monotonic() + timeout
        while __import__("time").monotonic() < end:
            if self.connected:
                return True
            __import__("time").sleep(0.02)
        return self.connected

    def write(self, data: bytes) -> bool:
        if not self.connected or self.handle is None:
            return False
        written = wintypes.DWORD(0)
        ok = k32.WriteFile(self.handle, data, len(data), ctypes.byref(written), None)
        if not ok or written.value != len(data):
            self.connected = False
            return False
        return True

    def reset(self) -> None:
        handle, self.handle = self.handle, None
        self.connected = False
        if handle is not None:
            try:
                k32.DisconnectNamedPipe(handle)
            except Exception:
                pass
            try:
                k32.CloseHandle(handle)
            except Exception:
                pass

    def reconnect(self) -> None:
        self.reset()
        try:
            self.create()
        except OSError:
            pass


def pack_frame(views: Sequence[Tuple[int, bool, Sequence[float]]]) -> bytes:
    """views: (index, valid, 12 matrix floats)."""
    out = bytearray()
    out += struct.pack("<II", MAGIC, TRACKER_COUNT)
    by_index = {index: (valid, m) for index, valid, m in views}
    for index in range(TRACKER_COUNT):
        valid, matrix = by_index.get(index, (False, [0.0] * 12))
        out += struct.pack("<II", index, 1 if valid else 0)
        out += struct.pack("<12f", *matrix)
    return bytes(out)
