"""SteamVR dashboard overlay for FBT Relay.

Creates a real dashboard overlay (IVROverlay::CreateDashboardOverlay), renders a
simple panel with PIL and handles laser/mouse clicks on buttons.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

import openvr
from PIL import Image, ImageDraw, ImageFont

FONT_PATH = os.path.join(os.path.dirname(__file__), "assets", "fonts", "Manrope-Regular.ttf")


@dataclass
class Button:
    key: str
    label: str
    rect: Tuple[int, int, int, int]  # x0, y0, x1, y1 in overlay pixels


class OverlayPanel:
    def __init__(self, key: str = "vrcal.panel", name: str = "FBT Relay", width: int = 900, height: int = 640) -> None:
        self.width = width
        self.height = height
        self.overlay = openvr.VROverlay()
        self.handle, self.thumb = self.overlay.createDashboardOverlay(key, name)
        self.overlay.setOverlayWidthInMeters(self.handle, 1.4)
        try:
            self.overlay.setOverlayFlag(self.handle, openvr.VROverlayFlags_VisibleInDashboard, True)
        except Exception:
            pass
        try:
            self.overlay.setDashboardOverlaySceneProcess(self.handle, os.getpid())
        except Exception:
            pass
        self.buttons: List[Button] = []
        self.hover: Optional[str] = None
        self._image = Image.new("RGBA", (width, height), (20, 22, 28, 255))
        self._font_big = ImageFont.truetype(FONT_PATH, 42)
        self._font = ImageFont.truetype(FONT_PATH, 26)
        self._font_small = ImageFont.truetype(FONT_PATH, 20)

    # -- rendering --------------------------------------------------------
    def render(self, lines: List[str], buttons: List[Button], footer: str = "") -> None:
        img = self._image
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, self.width, self.height], fill=(20, 22, 28, 255))
        draw.text((32, 24), "FBT Relay — SlimeVR → VRChat", font=self._font_big, fill=(240, 240, 245, 255))
        draw.line([(32, 86), (self.width - 32, 86)], fill=(70, 74, 86, 255), width=2)

        y = 110
        for line in lines:
            draw.text((32, y), line, font=self._font, fill=(210, 214, 222, 255))
            y += 38

        self.buttons = buttons
        for button in buttons:
            x0, y0, x1, y1 = button.rect
            hovered = button.key == self.hover
            fill = (64, 120, 200, 255) if hovered else (44, 52, 70, 255)
            draw.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=fill, outline=(90, 100, 130, 255), width=2)
            bbox = draw.textbbox((0, 0), button.label, font=self._font_small)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text((x0 + (x1 - x0 - tw) / 2, y0 + (y1 - y0 - th) / 2 - 2), button.label,
                      font=self._font_small, fill=(245, 246, 250, 255))

        if footer:
            draw.text((32, self.height - 46), footer, font=self._font_small, fill=(150, 156, 170, 255))

        data = img.tobytes("raw", "RGBA")
        tmp_png = os.path.join(os.environ.get("TEMP", "."), "vrcal_panel.png")
        try:
            img.save(tmp_png, "PNG")
            self.overlay.setOverlayFromFile(self.handle, tmp_png)
            if self.thumb:
                self.overlay.setOverlayFromFile(self.thumb, tmp_png)
            return
        except Exception:
            pass
        try:
            self.overlay.setOverlayRaw(self.handle, data, self.width, self.height, 4)
        except Exception:
            try:
                self.overlay.setOverlayRaw(self.handle, self.width, self.height, 4, data)
            except Exception:
                pass

    # -- input ------------------------------------------------------------
    def poll_events(self) -> List[str]:
        """Returns button keys that were clicked in this batch."""
        clicked: List[str] = []
        event = openvr.VREvent_t()
        while True:
            try:
                ok = self.overlay.pollNextOverlayEvent(self.handle, event)
            except Exception:
                break
            if not ok:
                break
            etype = event.eventType
            if etype == openvr.VREvent_MouseMove:
                x = event.data.mouse.x * self.width
                y = (1.0 - event.data.mouse.y) * self.height
                self.hover = self._hit(x, y)
            elif etype == openvr.VREvent_MouseButtonDown:
                x = event.data.mouse.x * self.width
                y = (1.0 - event.data.mouse.y) * self.height
                hit = self._hit(x, y)
                if hit:
                    clicked.append(hit)
        return clicked

    def _hit(self, x: float, y: float) -> Optional[str]:
        for button in self.buttons:
            x0, y0, x1, y1 = button.rect
            if x0 <= x <= x1 and y0 <= y <= y1:
                return button.key
        return None

    def destroy(self) -> None:
        try:
            self.overlay.destroyOverlay(self.handle)
        except Exception:
            pass
