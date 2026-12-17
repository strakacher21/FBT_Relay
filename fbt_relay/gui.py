"""Desktop GUI for FBT Relay."""
from __future__ import annotations

import json
import os
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Dict

import customtkinter as ctk

from .config import TRACKER_ROLES, data_dir, load_settings, save_settings
from .slimevr_model import load_proportions

BG = "#15131C"
CARD = "#211E2D"
CARD_ALT = "#2A2638"
CARD_HOVER = "#342F43"
BORDER = "#322D43"
TEXT = "#F5F3FF"
MUTED = "#A29BB8"
ACCENT = "#2DD4BF"
ACCENT_HOVER = "#14B8A6"
WARNING = "#FBBF24"
LABEL = "#C4BED8"
TRACK_INACTIVE = "#4D4864"
APP_TITLE = "FBT Relay"
FONT_FAMILY = "Manrope"
FONT_FAMILY_SEMIBOLD = "Manrope SemiBold"
# SlimeVR's saved normal window bounds, used as the startup size.
NORMAL_WIDTH = 1306
NORMAL_HEIGHT = 727

ROLE_ORDER = [
    "WAIST",
    "CHEST",
    "LEFT_FOOT",
    "RIGHT_FOOT",
    "LEFT_KNEE",
    "RIGHT_KNEE",
    "LEFT_ELBOW",
    "RIGHT_ELBOW",
]
ROLE_NAMES = {
    "WAIST": "Waist",
    "CHEST": "Chest",
    "LEFT_FOOT": "Left Foot",
    "RIGHT_FOOT": "Right Foot",
    "LEFT_KNEE": "Left Knee",
    "RIGHT_KNEE": "Right Knee",
    "LEFT_ELBOW": "Left Elbow",
    "RIGHT_ELBOW": "Right Elbow",
}

POS_AXES = [
    ("Right", -50.0, 50.0, 0.5),
    ("Up", -50.0, 50.0, 0.5),
    ("Forward", -50.0, 50.0, 0.5),
]
ROT_AXES = [
    ("Pitch", -90.0, 90.0, 1.0),
    ("Yaw", -180.0, 180.0, 1.0),
    ("Roll", -90.0, 90.0, 1.0),
]


class ThinTrackSlider(ctk.CTkSlider):
    """CTkSlider with a 3 px track while keeping the stock knob size."""

    TRACK_WIDTH = 3

    def __init__(self, master, **kwargs) -> None:
        self._custom_track_bg = None
        self._custom_track_fg = None
        super().__init__(master, **kwargs)
        self._custom_track_bg = self._canvas.create_line(
            0,
            0,
            0,
            0,
            width=self._apply_widget_scaling(self.TRACK_WIDTH),
            capstyle=tk.ROUND,
        )
        self._custom_track_fg = self._canvas.create_line(
            0,
            0,
            0,
            0,
            width=self._apply_widget_scaling(self.TRACK_WIDTH),
            capstyle=tk.ROUND,
        )
        self._draw()

    def _draw(self, no_color_updates: bool = False) -> None:
        super()._draw(no_color_updates)
        for tag in ("border_parts", "inner_parts", "progress_parts"):
            self._canvas.itemconfig(tag, state="hidden")
        if self._custom_track_bg is None:
            return
        self._update_custom_track()

    def _update_custom_track(self) -> None:
        width = self._apply_widget_scaling(self._current_width)
        height = self._apply_widget_scaling(self._current_height)
        radius = min(
            self._apply_widget_scaling(self._corner_radius),
            width / 2,
            height / 2,
        )
        button_length = self._apply_widget_scaling(self._button_length)
        knob_x = (
            radius
            + button_length / 2
            + (width - 2 * radius - button_length) * self._value
        )
        center_y = height / 2
        line_width = self._apply_widget_scaling(self.TRACK_WIDTH)
        inactive = self._apply_appearance_mode(self._fg_color)
        active = self._apply_appearance_mode(self._progress_color)
        self._canvas.coords(self._custom_track_bg, 0, center_y, width, center_y)
        self._canvas.coords(self._custom_track_fg, 0, center_y, knob_x, center_y)
        self._canvas.itemconfig(self._custom_track_bg, fill=inactive, width=line_width)
        self._canvas.itemconfig(self._custom_track_fg, fill=active, width=line_width)
        self._canvas.tag_lower(self._custom_track_fg)
        self._canvas.tag_lower(self._custom_track_bg)
        self._canvas.tag_raise("slider_parts")


class Gui:
    def __init__(self, listen_port: int = 9100, rate: float = 72.0) -> None:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.listen_port = listen_port
        self.rate = rate
        self.path = os.environ.get("VRCAL_CUSTOM_OFFSETS") or os.path.join(
            data_dir(), "custom_offsets.json"
        )
        self.proportions_path = os.environ.get("VRCAL_PROPORTIONS") or os.path.join(
            data_dir(), "body-proportions.json"
        )
        self.default_proportions_path = os.path.join(
            os.path.dirname(__file__), "default_body_proportions.json"
        )
        self.assets = os.path.join(os.path.dirname(__file__), "assets")
        self.icon_path = os.path.join(self.assets, "fbt_relay.ico")

        self.data = self._load_file()
        self._syncing = False
        self._pending_save = None
        self._closed = False
        self._loaded_fonts: list[str] = []
        self._window_scale = 1.0
        self._normal_window_size: tuple[int, int] | None = None
        self._normal_window_pixels: tuple[int, int] | None = None
        self._window_state = None
        self._window_scale_job = None
        self._content_fit_job = None
        self._last_configure_size = None
        self._restoring_normal = False
        self._padding_base: dict | None = None

        ctk.set_window_scaling(1.0)
        ctk.set_widget_scaling(1.0)
        self.root = ctk.CTk()
        self.root.title(APP_TITLE)
        self.root.configure(fg_color=BG)
        self.root.geometry(f"{NORMAL_WIDTH}x{NORMAL_HEIGHT}")
        self.root.minsize(1040, 560)
        self._tune_windows_resize()

        self.enabled_var = tk.BooleanVar(value=bool(self.data.get("enabled", True)))
        self.save_var = tk.StringVar(value="")
        self.proportions_var = tk.StringVar(value="—")
        self.props_note_var = tk.StringVar(value="")
        self.enabled_count_var = tk.StringVar(value="")

        self._settings = load_settings()
        enabled = set(self._settings.get("roles") or [])
        self.role_vars: Dict[str, tk.BooleanVar] = {
            role: tk.BooleanVar(value=role in enabled) for role in TRACKER_ROLES
        }
        self.pos_scales: Dict[str, list[ctk.CTkSlider]] = {}
        self.pos_entries: Dict[str, list[tk.StringVar]] = {}
        self.rot_scales: Dict[str, list[ctk.CTkSlider]] = {}
        self.rot_entries: Dict[str, list[tk.StringVar]] = {}

        self._load_bundled_fonts()
        self._create_fonts()
        self._load_icons()
        self._build()
        self._load_all_roles()
        self._refresh_role_ui()
        self._refresh_proportions()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        # A tag present only on the toplevel avoids handling every child Configure.
        self._resize_bindtag = f"FbtRelayRoot{id(self.root)}"
        self.root.bindtags((self._resize_bindtag,) + self.root.bindtags())
        self.root.bind_class(self._resize_bindtag, "<Configure>", self._on_root_configure)
        self.root.after(250, self._finalize_launch_layout)
        self.root.after(300, self._center_window)
        self.root.after(120, self._style_titlebar)

    # -- assets -----------------------------------------------------------
    def _load_bundled_fonts(self) -> None:
        """Load the bundled Manrope files for this process only."""
        try:
            import ctypes

            for filename in (
                "Manrope-Regular.ttf",
                "Manrope-SemiBold.ttf",
                "Manrope-Bold.ttf",
            ):
                path = os.path.abspath(os.path.join(self.assets, "fonts", filename))
                if not os.path.isfile(path):
                    continue
                if ctypes.windll.gdi32.AddFontResourceExW(path, 0x10, 0):
                    self._loaded_fonts.append(path)
        except Exception:  # noqa: BLE001
            pass

    def _create_fonts(self) -> None:
        self.font_subtitle = ctk.CTkFont(family=FONT_FAMILY, size=17, weight="bold")
        self.font_section = ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold")
        self.font_role_name = ctk.CTkFont(
            family=FONT_FAMILY, size=12, weight="bold"
        )
        self.font_button = ctk.CTkFont(family=FONT_FAMILY_SEMIBOLD, size=11)
        self.font_body = ctk.CTkFont(family=FONT_FAMILY, size=13)
        self.font_small = ctk.CTkFont(family=FONT_FAMILY_SEMIBOLD, size=12)
        self.font_tiny = ctk.CTkFont(family=FONT_FAMILY_SEMIBOLD, size=11)
        self.font_entry = ctk.CTkFont(family=FONT_FAMILY_SEMIBOLD, size=13)

    def _load_icons(self) -> None:
        try:
            self.root.iconbitmap(self.icon_path)
        except Exception:  # noqa: BLE001
            pass

    def _style_titlebar(self) -> None:
        """Ask Windows to draw a dark title bar for the window."""
        try:
            import ctypes

            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            value = ctypes.c_int(1)
            for attribute in (20, 19):
                if (
                    ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
                    )
                    == 0
                ):
                    break

            def colorref(hex_color: str) -> int:
                h = hex_color.lstrip("#")
                r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
                return r | (g << 8) | (b << 16)

            for attribute, hex_color in ((35, BG), (36, TEXT)):
                color = ctypes.c_uint(colorref(hex_color))
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(color), ctypes.sizeof(color)
                )
        except Exception:  # noqa: BLE001
            pass

    def _tune_windows_resize(self) -> None:
        """Avoid full redraws of every Tk child window on each resize."""
        if sys.platform != "win32":
            return
        try:
            import ctypes

            user32 = ctypes.windll.user32
            user32.GetParent.argtypes = [ctypes.c_void_p]
            user32.GetParent.restype = ctypes.c_void_p
            user32.GetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.GetClassLongPtrW.restype = ctypes.c_ssize_t
            user32.SetClassLongPtrW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_ssize_t,
            ]
            user32.SetClassLongPtrW.restype = ctypes.c_ssize_t
            style_index = -26  # GCL_STYLE
            redraw_bits = 0x0003  # CS_HREDRAW | CS_VREDRAW
            handles = [self.root.winfo_id(), user32.GetParent(self.root.winfo_id())]
            for handle in handles:
                if not handle:
                    continue
                style = user32.GetClassLongPtrW(handle, style_index)
                user32.SetClassLongPtrW(handle, style_index, style & ~redraw_bits)
        except Exception:  # noqa: BLE001
            pass

    def _center_window(self) -> None:
        try:
            import ctypes

            self.root.update_idletasks()
            width = self.root.winfo_width()
            height = self.root.winfo_height()
            screen_w = ctypes.windll.user32.GetSystemMetrics(0)
            screen_h = ctypes.windll.user32.GetSystemMetrics(1)
            x = max(0, (screen_w - width) // 2)
            y = max(0, (screen_h - height) // 2 - 30)
            self.root.geometry(f"+{x}+{y}")
        except Exception:  # noqa: BLE001
            pass

    def _finalize_launch_layout(self) -> None:
        if self._closed:
            return
        self._window_state = self.root.state()
        self._remember_normal_size()
        self._position_header_separator()

    def _remember_normal_size(self) -> None:
        if (
            self.root.state() != "normal"
            or self._window_scale != 1.0
            or self._restoring_normal
        ):
            return
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        if width > 100 and height > 100:
            self._normal_window_size = (
                int(self.root._current_width),
                int(self.root._current_height),
            )
            self._normal_window_pixels = (width, height)

    def _on_root_configure(self, event=None) -> None:
        if self._closed or event is None or event.widget is not self.root:
            return
        size = (event.width, event.height)
        if size == self._last_configure_size:
            return
        self._last_configure_size = size
        state = self.root.state()
        if self._content_fit_job is not None:
            self.root.after_cancel(self._content_fit_job)
        self._content_fit_job = self.root.after(120, self._fit_content_width)
        if state == "normal":
            self._remember_normal_size()
        if state in ("normal", "zoomed") and state != self._window_state:
            self._window_state = state
            self._schedule_window_scale()

    def _schedule_window_scale(self) -> None:
        if self._window_scale_job is not None:
            try:
                self.root.after_cancel(self._window_scale_job)
            except Exception:  # noqa: BLE001
                pass
        self._window_scale_job = self.root.after(80, self._update_window_scale)

    def _update_window_scale(self) -> None:
        self._window_scale_job = None
        if self._closed:
            return
        state = self.root.state()
        if state == "zoomed":
            self._apply_maximized_scale()
        elif state == "normal":
            self._restore_normal_scale()

    def _apply_maximized_scale(self) -> None:
        if self._normal_window_size is None or self._normal_window_pixels is None:
            self._remember_normal_size()
        if self._normal_window_pixels is None:
            return
        normal_w, normal_h = self._normal_window_pixels
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        if width <= 0 or height <= 0:
            return
        factor = min(width / normal_w, height / normal_h, 2.0)
        self._apply_widget_scale(max(1.0, factor))

    def _restore_normal_scale(self) -> None:
        self._restoring_normal = True
        try:
            self._apply_widget_scale(1.0)
            if self._normal_window_size is not None:
                width, height = self._normal_window_size
                self.root.geometry(f"{width}x{height}")
            self.root.update_idletasks()
        finally:
            self._restoring_normal = False
        self._position_header_separator()

    def _collect_content_padding(self) -> None:
        self._padding_base = {}

        def visit(widget) -> None:
            if not isinstance(widget, ctk.CTkBaseClass):
                return
            manager = None
            info = {}
            for candidate in ("pack", "grid"):
                try:
                    found = getattr(widget, f"{candidate}_info")()
                except tk.TclError:
                    continue
                if found:
                    manager = candidate
                    info = found
                    break
            if manager is not None:
                self._padding_base[widget] = (
                    manager,
                    {
                        key: info.get(key, 0)
                        for key in ("padx", "pady", "ipadx", "ipady")
                    },
                )
            for child in widget.winfo_children():
                visit(child)

        visit(self.content)

    def _scale_content_padding(self, factor: float) -> None:
        if self._padding_base is None:
            self._collect_content_padding()
        for widget, (manager, base) in self._padding_base.items():
            options = {
                key: self._scale_padding_value(value, factor)
                for key, value in base.items()
            }
            try:
                if manager == "pack":
                    widget.pack_configure(**options)
                else:
                    widget.grid_configure(**options)
            except tk.TclError:
                pass

    def _scale_padding_value(self, value, factor: float):
        if isinstance(value, (tuple, list)):
            return tuple(self._scale_padding_value(item, factor) for item in value)
        return int(round(float(value) * factor))

    def _apply_widget_scale(self, factor: float) -> None:
        factor = max(1.0, min(2.0, factor))
        if abs(factor - self._window_scale) < 0.001:
            return
        self._window_scale = factor
        ctk.set_widget_scaling(factor)
        self._scale_content_padding(factor)
        self.root.update_idletasks()
        self._position_header_separator()

    def _position_header_separator(self) -> None:
        separator = getattr(self, "header_separator", None)
        left = getattr(self, "header_left", None)
        right = getattr(self, "header_right", None)
        if separator is None or left is None or right is None:
            return
        y = min(left.winfo_y(), right.winfo_y())
        height = max(left.winfo_height(), right.winfo_height())
        separator.place_configure(relx=0.5, y=y, height=height, anchor="n")

    # -- data -------------------------------------------------------------
    def _load_file(self) -> dict:
        data = {
            "enabled": True,
            "offsets": {
                role: {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]} for role in ROLE_ORDER
            },
        }
        try:
            with open(self.path, encoding="utf-8") as fh:
                raw = json.load(fh)
        except Exception:  # noqa: BLE001
            return data
        try:
            data["enabled"] = bool(raw.get("enabled", True))
            src = raw.get("offsets") or {}
            for role in ROLE_ORDER:
                off = src.get(role) or {}
                pos = off.get("pos") or [0.0, 0.0, 0.0]
                rot = off.get("rot") or [0.0, 0.0, 0.0]
                data["offsets"][role] = {
                    "pos": [float(pos[i]) for i in range(3)],
                    "rot": [float(rot[i]) for i in range(3)],
                }
        except Exception:  # noqa: BLE001
            pass
        return data

    def _save_file(self) -> None:
        payload = {"enabled": bool(self.enabled_var.get()), "offsets": self.data["offsets"]}
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)
        self.save_var.set("Saved " + time.strftime("%H:%M:%S"))

    def _schedule_save(self) -> None:
        if self._syncing:
            return
        if self._pending_save is not None:
            self.root.after_cancel(self._pending_save)
        self._pending_save = self.root.after(150, self._do_save)

    def _do_save(self) -> None:
        self._pending_save = None
        try:
            self._save_file()
        except Exception as exc:  # noqa: BLE001
            self.save_var.set(f"Save failed: {exc}")

    # -- layout -----------------------------------------------------------
    def _build(self) -> None:
        content = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        self.content = content
        self._build_trackers_section(content)
        content.place(x=24, y=18)

    def _fit_content_width(self) -> None:
        self._content_fit_job = None
        if self._closed:
            return
        dpi = self.root._get_window_scaling()
        margin = round(24 * dpi * self._window_scale)
        top = round(18 * dpi * self._window_scale)
        width = max(1, self.root.winfo_width() - 2 * margin)
        bounds = (margin, top, width)
        if bounds != getattr(self, "_content_bounds", None):
            self._content_bounds = bounds
            # Use Tk pixel coordinates; CTk's place wrapper would scale them again.
            tk.Place.place_configure(self.content, x=margin, y=top, width=width)

    def _card(self, parent: ctk.CTkBaseClass) -> ctk.CTkFrame:
        return ctk.CTkFrame(
            parent,
            fg_color=CARD,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
        )

    # -- trackers / offsets -----------------------------------------------
    def _slider_row(
        self, parent: ctk.CTkBaseClass, role: str, kind: str, index: int
    ) -> None:
        name, low, high, step = (POS_AXES if kind == "pos" else ROT_AXES)[index]
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=0)
        ctk.CTkLabel(
            row, text=name, width=46, anchor="w", font=self.font_tiny, text_color=TEXT
        ).pack(side="left")
        ctk.CTkButton(
            row,
            text="−",
            width=20,
            height=20,
            corner_radius=6,
            border_width=1,
            fg_color=CARD,
            hover_color=CARD_HOVER,
            border_color=BORDER,
            text_color=TEXT,
            font=self.font_tiny,
            command=lambda r=role, i=index, k=kind: self._nudge(r, k, i, -1.0),
        ).pack(side="left", padx=(4, 0))
        text = tk.StringVar(value="0.0")
        entry = ctk.CTkEntry(
            row,
            width=40,
            height=21,
            corner_radius=6,
            border_width=1,
            fg_color=CARD,
            border_color=BORDER,
            text_color=TEXT,
            font=self.font_tiny,
            justify="center",
            textvariable=text,
        )
        entry.pack(side="right", padx=(4, 0))
        ctk.CTkButton(
            row,
            text="+",
            width=20,
            height=20,
            corner_radius=6,
            border_width=1,
            fg_color=CARD,
            hover_color=CARD_HOVER,
            border_color=BORDER,
            text_color=TEXT,
            font=self.font_tiny,
            command=lambda r=role, i=index, k=kind: self._nudge(r, k, i, 1.0),
        ).pack(side="right", padx=(0, 4))
        slider = ThinTrackSlider(
            row,
            from_=low,
            to=high,
            number_of_steps=max(1, int(round((high - low) / step))),
            height=12,
            corner_radius=6,
            fg_color=TRACK_INACTIVE,
            progress_color=ACCENT,
            button_color="#FFFFFF",
            button_hover_color="#E5E7EB",
            command=lambda _value, r=role, i=index, k=kind: self._on_slider(r, k, i),
        )
        slider.pack(side="left", fill="x", expand=True, padx=(4, 0))
        if kind == "pos":
            self.pos_scales.setdefault(role, []).append(slider)
            self.pos_entries.setdefault(role, []).append(text)
        else:
            self.rot_scales.setdefault(role, []).append(slider)
            self.rot_entries.setdefault(role, []).append(text)
        text.trace_add(
            "write",
            lambda *_args, r=role, i=index, k=kind: self._on_entry(r, k, i),
        )

    def _role_card(self, parent: ctk.CTkBaseClass, role: str) -> ctk.CTkFrame:
        card = ctk.CTkFrame(
            parent,
            fg_color=CARD_ALT,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=8, pady=(6, 1))
        ctk.CTkLabel(
            head, text=ROLE_NAMES[role], font=self.font_role_name, text_color=TEXT
        ).pack(side="left")
        ctk.CTkButton(
            head,
            text="Reset",
            width=44,
            height=22,
            corner_radius=6,
            fg_color=CARD,
            hover_color=CARD_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            font=self.font_tiny,
            command=lambda r=role: self._reset_tracker(r),
        ).pack(side="right")
        ctk.CTkSwitch(
            head,
            text="",
            width=34,
            switch_width=30,
            switch_height=16,
            variable=self.role_vars[role],
            command=self._on_role_toggle,
            fg_color=BORDER,
            progress_color=ACCENT,
            button_color="#FFFFFF",
            button_hover_color="#E5E7EB",
        ).pack(side="right", padx=(0, 6))

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=6, pady=(0, 6))
        for title, kind in (
            ("Position (cm)", "pos"),
            ("Rotation (°)", "rot"),
        ):
            ctk.CTkLabel(
                body, text=title, font=self.font_tiny, text_color=LABEL
            ).pack(anchor="w", padx=2, pady=(1, 0))
            for index in range(3):
                self._slider_row(body, role, kind, index)
        return card

    def _toolbar_button(self, parent: ctk.CTkBaseClass, text: str, command) -> ctk.CTkButton:
        width = max(56, int(self.font_button.measure(text)) + 16)
        return ctk.CTkButton(
            parent,
            text=text,
            width=width,
            height=30,
            corner_radius=8,
            fg_color=CARD_ALT,
            hover_color=CARD_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            font=self.font_button,
            command=command,
        )

    def _build_trackers_section(self, parent: ctk.CTkBaseClass) -> None:
        card = self._card(parent)
        card.pack(fill="x")
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=8, pady=(2, 8))
        for column in range(4):
            grid.grid_columnconfigure(column, weight=1, uniform="role")
        grid.grid_rowconfigure(0, minsize=42)

        left = ctk.CTkFrame(grid, fg_color="transparent")
        left.grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="ew",
            padx=(4, 4),
            pady=(6, 6),
        )
        ctk.CTkLabel(
            left, text="Proportions", font=self.font_section, text_color=MUTED
        ).pack(side="left")
        left_controls = ctk.CTkFrame(left, fg_color="transparent")
        left_controls.pack(side="left", padx=(8, 0))
        self._toolbar_button(
            left_controls, "Import…", self._import_proportions
        ).pack(side="left")
        self.props_reset_button = self._toolbar_button(
            left_controls, "Reset", self._reset_proportions
        )
        self.props_reset_button.pack(side="left", padx=(4, 0))
        self.header_left = left

        right = ctk.CTkFrame(grid, fg_color="transparent")
        right.grid(
            row=0,
            column=2,
            columnspan=2,
            sticky="ew",
            padx=(4, 4),
            pady=(6, 6),
        )
        ctk.CTkLabel(
            right, text="Trackers & Offsets", font=self.font_section, text_color=MUTED
        ).pack(side="left")
        right_controls = ctk.CTkFrame(right, fg_color="transparent")
        right_controls.pack(side="right")
        ctk.CTkLabel(
            right_controls,
            textvariable=self.enabled_count_var,
            font=self.font_tiny,
            text_color=ACCENT,
        ).pack(side="left")
        self._toolbar_button(
            right_controls, "Reset All", self._reset_all
        ).pack(side="left", padx=(4, 0))
        self._toolbar_button(
            right_controls, "Import Offsets…", self._import_offsets
        ).pack(side="left", padx=(4, 0))
        self._toolbar_button(
            right_controls, "Export Offsets…", self._export_offsets
        ).pack(side="left", padx=(4, 0))
        ctk.CTkSwitch(
            right_controls,
            text="Apply offsets",
            variable=self.enabled_var,
            command=self._on_enabled_toggle,
            fg_color=BORDER,
            progress_color=ACCENT,
            button_color="#FFFFFF",
            button_hover_color="#E5E7EB",
            text_color=TEXT,
            font=self.font_small,
        ).pack(side="left", padx=(6, 0))
        self.header_right = right

        self.header_separator = tk.Frame(
            grid,
            width=1,
            bg=BORDER,
            highlightthickness=0,
            bd=0,
        )
        self.header_separator.place(relx=0.5, y=6, height=30, anchor="n")

        for index, role in enumerate(ROLE_ORDER):
            role_card = self._role_card(grid, role)
            role_card.grid(
                row=1 + index // 4,
                column=index % 4,
                sticky="nsew",
                padx=4,
                pady=4,
            )

    # -- editing ----------------------------------------------------------
    def _load_tracker(self, role: str) -> None:
        off = self.data["offsets"].get(role) or {
            "pos": [0.0, 0.0, 0.0],
            "rot": [0.0, 0.0, 0.0],
        }
        self._syncing = True
        try:
            for i in range(3):
                self.pos_scales[role][i].set(round(off["pos"][i] * 100.0, 1))
                self.pos_entries[role][i].set(f"{off['pos'][i] * 100.0:.1f}")
                self.rot_scales[role][i].set(round(off["rot"][i], 1))
                self.rot_entries[role][i].set(f"{off['rot'][i]:.1f}")
        finally:
            self._syncing = False

    def _load_all_roles(self) -> None:
        for role in ROLE_ORDER:
            self._load_tracker(role)

    def _nudge(self, role: str, kind: str, index: int, delta: float) -> None:
        _name, low, high, _step = (POS_AXES if kind == "pos" else ROT_AXES)[index]
        slider = (
            self.pos_scales if kind == "pos" else self.rot_scales
        )[role][index]
        current = slider.get()
        value = max(low, min(high, current + delta))
        if abs(value - current) < 1e-9:
            return
        slider.set(value)
        self._on_slider(role, kind, index)

    def _on_slider(self, role: str, kind: str, index: int) -> None:
        if self._syncing:
            return
        off = self.data["offsets"].setdefault(
            role, {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
        )
        if kind == "pos":
            value = self.pos_scales[role][index].get() / 100.0
            off["pos"][index] = value
            self._syncing = True
            try:
                self.pos_entries[role][index].set(f"{value * 100.0:.1f}")
            finally:
                self._syncing = False
        else:
            value = self.rot_scales[role][index].get()
            off["rot"][index] = value
            self._syncing = True
            try:
                self.rot_entries[role][index].set(f"{value:.1f}")
            finally:
                self._syncing = False
        self._schedule_save()

    def _on_entry(self, role: str, kind: str, index: int) -> None:
        if self._syncing:
            return
        off = self.data["offsets"].setdefault(
            role, {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
        )
        if kind == "pos":
            raw = self.pos_entries[role][index].get().replace(",", ".").strip()
            try:
                val = float(raw)
            except ValueError:
                return
            off["pos"][index] = val / 100.0
            self._syncing = True
            try:
                self.pos_scales[role][index].set(round(val, 1))
            finally:
                self._syncing = False
        else:
            raw = self.rot_entries[role][index].get().replace(",", ".").strip()
            try:
                val = float(raw)
            except ValueError:
                return
            off["rot"][index] = val
            self._syncing = True
            try:
                self.rot_scales[role][index].set(round(val, 1))
            finally:
                self._syncing = False
        self._schedule_save()

    # -- roles ------------------------------------------------------------
    def _refresh_role_ui(self) -> None:
        roles = [role for role in TRACKER_ROLES if self.role_vars[role].get()]
        self.enabled_count_var.set(f"{len(roles)}/{len(TRACKER_ROLES)}")

    def _on_role_toggle(self, *_args) -> None:
        roles = [role for role in TRACKER_ROLES if self.role_vars[role].get()]
        self._settings["roles"] = roles
        try:
            save_settings(self._settings)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"Could not save tracker roles: {exc}")
        self._settings = load_settings()
        self._refresh_role_ui()

    # -- proportions ------------------------------------------------------
    def _refresh_proportions(self) -> None:
        imported = load_proportions(self.proportions_path) is not None
        default = False
        if not imported:
            default = load_proportions(self.default_proportions_path) is not None
        if imported:
            self.proportions_var.set("Imported")
            self.props_reset_button.configure(state="normal")
        elif default:
            self.proportions_var.set("Built-in")
            self.props_reset_button.configure(state="disabled")
        else:
            self.proportions_var.set("Not found")
            self.props_reset_button.configure(state="disabled")

    def _import_proportions(self) -> None:
        path = filedialog.askopenfilename(
            title="Select SlimeVR body-proportions.json",
            filetypes=[("SlimeVR proportions", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        if load_proportions(path) is None:
            messagebox.showerror(
                APP_TITLE,
                "The file does not contain SlimeVR proportions (skeletonParts missing).",
            )
            return
        try:
            with open(path, encoding="utf-8") as fh:
                raw = fh.read()
            os.makedirs(os.path.dirname(self.proportions_path), exist_ok=True)
            tmp = self.proportions_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(raw)
            os.replace(tmp, self.proportions_path)
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"Could not save proportions: {exc}")
            return
        self._refresh_proportions()
        self.props_note_var.set("Restart SteamVR to apply.")

    def _reset_proportions(self) -> None:
        if not messagebox.askyesno(APP_TITLE, "Reset to built-in proportions?"):
            return
        try:
            os.remove(self.proportions_path)
        except FileNotFoundError:
            pass
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"Could not remove the file: {exc}")
            return
        self._refresh_proportions()
        self.props_note_var.set("Restart SteamVR to apply.")

    # -- offsets import / export ------------------------------------------
    @staticmethod
    def _offset_vector(value, label: str) -> list[float]:
        if not isinstance(value, (list, tuple)) or len(value) != 3:
            raise ValueError(f"{label} must contain three numbers")
        return [float(value[0]), float(value[1]), float(value[2])]

    def _export_offsets(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Export offset settings",
            defaultextension=".json",
            initialfile="fbt_relay_offsets.json",
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        payload = {
            "enabled": bool(self.enabled_var.get()),
            "offsets": self.data["offsets"],
        }
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, ensure_ascii=False)
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"Could not export offsets: {exc}")
            return
        self.save_var.set("Exported " + time.strftime("%H:%M:%S"))

    def _import_offsets(self) -> None:
        path = filedialog.askopenfilename(
            title="Import offset settings",
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
            if not isinstance(raw, dict):
                raise ValueError("JSON object expected")
            source = raw.get("offsets", raw)
            if not isinstance(source, dict):
                raise ValueError("Missing offsets object")
            new_offsets = {}
            for role in ROLE_ORDER:
                current = self.data["offsets"].get(role) or {
                    "pos": [0.0, 0.0, 0.0],
                    "rot": [0.0, 0.0, 0.0],
                }
                entry = source.get(role, current)
                if not isinstance(entry, dict):
                    raise ValueError(f"{role} must be an object")
                new_offsets[role] = {
                    "pos": self._offset_vector(entry.get("pos", current["pos"]), f"{role} pos"),
                    "rot": self._offset_vector(entry.get("rot", current["rot"]), f"{role} rot"),
                }
            if "enabled" in raw:
                self.enabled_var.set(bool(raw["enabled"]))
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror(APP_TITLE, f"Could not import offsets: {exc}")
            return
        self.data["offsets"] = new_offsets
        self._load_all_roles()
        self._save_file()
        self.save_var.set("Imported " + time.strftime("%H:%M:%S"))

    def _on_enabled_toggle(self) -> None:
        self._schedule_save()

    def _reset_tracker(self, role: str) -> None:
        self.data["offsets"][role] = {
            "pos": [0.0, 0.0, 0.0],
            "rot": [0.0, 0.0, 0.0],
        }
        self._load_tracker(role)
        self._schedule_save()

    def _reset_all(self) -> None:
        for role in ROLE_ORDER:
            self.data["offsets"][role] = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
        self._load_all_roles()
        self._schedule_save()

    def _open_folder(self) -> None:
        try:
            os.startfile(os.path.dirname(self.path))
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"Could not open the folder: {exc}")

    # -- lifecycle --------------------------------------------------------
    def _close(self) -> None:
        self._closed = True
        if self._content_fit_job is not None:
            self.root.after_cancel(self._content_fit_job)
        if self._pending_save is not None:
            try:
                self.root.after_cancel(self._pending_save)
            except Exception:  # noqa: BLE001
                pass
            self._pending_save = None
        try:
            self._save_file()
        except Exception:  # noqa: BLE001
            pass
        self.root.destroy()
        if self._loaded_fonts:
            try:
                import ctypes

                for path in self._loaded_fonts:
                    ctypes.windll.gdi32.RemoveFontResourceExW(path, 0x10, 0)
            except Exception:  # noqa: BLE001
                pass
            self._loaded_fonts = []

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    Gui().run()


if __name__ == "__main__":
    main()
