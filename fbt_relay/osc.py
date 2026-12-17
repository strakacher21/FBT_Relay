"""Minimal OSC encoder/decoder (no external deps).

Implements just enough of OSC 1.0 for VRChat:
  - messages: address + type tags + args (f, i, s)
  - bundles: '#bundle' with timetag + nested messages
"""
from __future__ import annotations

import struct
from typing import Any, List, Tuple


def _pad(data: bytes) -> bytes:
    rem = len(data) % 4
    return data + (b"\x00" * (4 - rem) if rem else b"")


def _write_osc_string(value: str) -> bytes:
    return _pad(value.encode("utf-8") + b"\x00")


def encode_message(address: str, *args: Any) -> bytes:
    tags = ","
    payload = b""
    for arg in args:
        if isinstance(arg, bool):
            tags += "i"
            payload += struct.pack(">i", int(arg))
        elif isinstance(arg, float):
            tags += "f"
            payload += struct.pack(">f", arg)
        elif isinstance(arg, int):
            tags += "i"
            payload += struct.pack(">i", arg)
        elif isinstance(arg, str):
            tags += "s"
            payload += _write_osc_string(arg)
        else:
            raise TypeError(f"unsupported OSC arg type: {type(arg)!r}")
    return _write_osc_string(address) + _write_osc_string(tags) + payload


def encode_bundle(*messages: bytes) -> bytes:
    return _pad(b"#bundle\x00") + struct.pack(">Q", 0) + b"".join(
        _pad(struct.pack(">i", len(m)) + m) for m in messages
    )


def _read_string(data: bytes, offset: int) -> Tuple[str, int]:
    end = data.index(b"\x00", offset)
    value = data[offset:end].decode("utf-8", "replace")
    offset = end + 1
    # skip padding to 4 bytes
    offset += (-offset) % 4
    return value, offset


def decode_message(data: bytes) -> Tuple[str, List[Any]]:
    """Decode a single OSC message -> (address, args)."""
    address, offset = _read_string(data, 0)
    if offset >= len(data):
        return address, []
    tags, offset = _read_string(data, offset)
    if not tags.startswith(","):
        return address, []
    args: List[Any] = []
    for tag in tags[1:]:
        if tag == "f":
            (value,) = struct.unpack_from(">f", data, offset)
            offset += 4
            args.append(value)
        elif tag == "i":
            (value,) = struct.unpack_from(">i", data, offset)
            offset += 4
            args.append(value)
        elif tag == "s":
            value, offset = _read_string(data, offset)
            args.append(value)
        else:
            # unsupported tags (blob, etc.) - stop
            break
    return address, args


def decode_packet(data: bytes) -> List[Tuple[str, List[Any]]]:
    """Decode a datagram, flattening bundles."""
    if data.startswith(b"#bundle\x00"):
        out: List[Tuple[str, List[Any]]] = []
        offset = 16  # '#bundle\0' + 8 byte timetag
        while offset + 4 <= len(data):
            (size,) = struct.unpack_from(">i", data, offset)
            offset += 4
            if size <= 0 or offset + size > len(data):
                break
            out.extend(decode_packet(data[offset : offset + size]))
            offset += size
            offset += (-offset) % 4
        return out
    return [decode_message(data)]


class OscSender:
    def __init__(self, host: str = "127.0.0.1", port: int = 9000) -> None:
        self.addr = (host, port)
        self.sock = None  # created lazily to survive VRChat restarts

    def send(self, *messages: bytes) -> None:
        if self.sock is None:
            import socket

            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if not messages:
            return
        payload = messages[0] if len(messages) == 1 else encode_bundle(*messages)
        try:
            self.sock.sendto(payload, self.addr)
        except OSError:
            pass


class OscListener:
    """Non-blocking OSC receiver (VRChat sends avatar changes to port 9001).

    The port may already be taken (e.g. Standable also listens for VRChat OSC),
    in which case the listener is simply disabled and avatar auto-switching is
    unavailable until the conflicting app is closed.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 9001) -> None:
        import socket

        self.sock = None
        self.error: str = ""
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.sock.bind((host, port))
            self.sock.setblocking(False)
        except OSError as exc:
            self.error = str(exc)
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    @property
    def available(self) -> bool:
        return self.sock is not None

    def poll(self) -> List[Tuple[str, List[Any]]]:
        if self.sock is None:
            return []
        messages: List[Tuple[str, List[Any]]] = []
        while True:
            try:
                data, _ = self.sock.recvfrom(65535)
            except BlockingIOError:
                break
            except OSError:
                break
            try:
                messages.extend(decode_packet(data))
            except Exception:
                continue
        return messages

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
