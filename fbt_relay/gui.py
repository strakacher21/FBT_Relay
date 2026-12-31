"""Desktop GUI for FBT Relay."""
from __future__ import annotations

import json
import os
import queue
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Dict

import customtkinter as ctk
from PIL import Image

try:
    import pystray
except Exception:  # noqa: BLE001 - the app still opens without a tray backend
    pystray = None

from .config import TRACKER_ROLES, data_dir, load_settings, save_settings
from .i18n import LANGUAGES, normalize_language, tr
from . import steamvr_setup
from . import templates as template_store

CARD = "#211E2D"
BG = CARD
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
# The bundled SemiBold face has no Cyrillic glyphs and Windows falls back to a
# different font for Russian. Use the full Manrope family for both languages.
FONT_FAMILY_SEMIBOLD = FONT_FAMILY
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

# Muted role palette for tracker cards (outline and near-neutral dark surface).
ROLE_COLORS = {
    "WAIST": "#9F7955",
    "CHEST": "#7088B0",
    "LEFT_FOOT": "#AE9B5C",
    "RIGHT_FOOT": "#AE9B5C",
    "LEFT_KNEE": "#718C68",
    "RIGHT_KNEE": "#718C68",
    "LEFT_ELBOW": "#A57383",
    "RIGHT_ELBOW": "#A57383",
}
ROLE_BACKGROUNDS = {
    "WAIST": "#2D2726",
    "CHEST": "#252A35",
    "LEFT_FOOT": "#2C2A24",
    "RIGHT_FOOT": "#2C2A24",
    "LEFT_KNEE": "#272D29",
    "RIGHT_KNEE": "#272D29",
    "LEFT_ELBOW": "#30262E",
    "RIGHT_ELBOW": "#30262E",
}
# Original SlimeVR colours remain on the role tooltip border.
ROLE_TOOLTIP_COLORS = {
    "WAIST": "#FFA500",
    "CHEST": "#7FFF00",
    "LEFT_FOOT": "#FFD700",
    "RIGHT_FOOT": "#FFD700",
    "LEFT_KNEE": "#7FFF00",
    "RIGHT_KNEE": "#7FFF00",
    "LEFT_ELBOW": "#CD5C5C",
    "RIGHT_ELBOW": "#CD5C5C",
}

TRACKER_STATUS_COLORS = {
    "never": "#8B879B",
    "lost": "#E06C75",
    "connected": "#82C95A",
    "applied": "#2BC4B6",
}
TRACKER_STATUS_TEXT = {
    "never": "Not connected",
    "lost": "Connection lost",
    "connected": "Connected · No offsets applied",
    "applied": "Connected · Offsets applied",
}
TRACKER_STATUS_POLL_MS = 500
TRACKER_STATUS_MAX_AGE = 5.0
TEMPLATE_ACTIVE_OUTLINE = "#3F9E96"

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
LANGUAGE_BY_LABEL = {label: code for code, label in LANGUAGES.items()}


def _role_palette(role: str) -> dict[str, str]:
    return {
        "outline": ROLE_COLORS.get(role, BORDER),
        "card": ROLE_BACKGROUNDS.get(role, CARD_ALT),
    }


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


class RoleScrollArea(ctk.CTkFrame):
    """Vertical scroll area for one tracker card body.

    The scrollbar appears only when the card is too short to show all rows.
    When there is enough room the body fills the available height, keeping the
    original spread-out card layout.
    """

    def __init__(
        self,
        master,
        background: str = CARD_ALT,
        scrollbar_button: str = TRACK_INACTIVE,
        scrollbar_hover: str = ACCENT,
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            self,
            bg=background,
            highlightthickness=0,
            bd=0,
            relief="flat",
            yscrollincrement=24,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = ctk.CTkScrollbar(
            self,
            orientation="vertical",
            command=self.canvas.yview,
            width=12,
            fg_color=background,
            button_color=scrollbar_button,
            button_hover_color=scrollbar_hover,
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.body = ctk.CTkFrame(self.canvas, fg_color="transparent")
        self.body._role_scroll_area = self
        self._window_id = self.canvas.create_window(
            (0, 0), window=self.body, anchor="nw"
        )
        self._scrollbar_visible = False
        self._sync_job = None
        self._last_size = (0, 0)

        self.body.bind("<Configure>", self._schedule_sync, add="+")
        self.canvas.bind("<Configure>", self._on_canvas_configure, add="+")
        self._schedule_sync()

    def _on_canvas_configure(self, event) -> None:
        size = (event.width, event.height)
        if size == self._last_size:
            return
        self._last_size = size
        self._schedule_sync()

    def _schedule_sync(self, _event=None) -> None:
        if self._sync_job is None:
            self._sync_job = self.after_idle(self._sync_layout)

    def _sync_layout(self) -> None:
        self._sync_job = None
        if not self.winfo_exists():
            return
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        if width <= 1 or height <= 1:
            return

        content_height = self.body.winfo_reqheight()
        window_height = max(content_height, height)
        self.canvas.itemconfigure(
            self._window_id, width=width, height=window_height
        )
        self.canvas.configure(scrollregion=(0, 0, width, window_height))

        needs_scrollbar = content_height > height + 1
        if needs_scrollbar != self._scrollbar_visible:
            self._scrollbar_visible = needs_scrollbar
            if needs_scrollbar:
                self.scrollbar.grid(
                    row=0, column=1, sticky="ns", padx=(2, 0)
                )
            else:
                self.scrollbar.grid_remove()
                self.canvas.yview_moveto(0.0)
            self._schedule_sync()

    def scroll_by(self, units: int) -> None:
        if self._scrollbar_visible and units:
            self.canvas.yview_scroll(units, "units")

    def destroy(self) -> None:
        if self._sync_job is not None:
            try:
                self.after_cancel(self._sync_job)
            except Exception:  # noqa: BLE001
                pass
            self._sync_job = None
        super().destroy()


class TemplateStrip(ctk.CTkFrame):
    """Horizontally scrollable template list with optional overflow menu."""

    def __init__(self, master, overflow_command, font) -> None:
        super().__init__(master, fg_color="transparent", width=230, height=32)
        self.grid_propagate(False)
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)

        self.canvas = tk.Canvas(
            self,
            bg=CARD,
            highlightthickness=0,
            bd=0,
            height=24,
            xscrollincrement=24,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = ctk.CTkScrollbar(
            self,
            orientation="horizontal",
            command=self.canvas.xview,
            height=7,
            fg_color=CARD,
            button_color=TRACK_INACTIVE,
            button_hover_color=ACCENT,
        )
        self.scrollbar.grid(
            row=1, column=0, sticky="ew", padx=(0, 4), pady=(1, 0)
        )
        self.scrollbar.grid_remove()
        self.canvas.configure(xscrollcommand=self.scrollbar.set)

        self.body = ctk.CTkFrame(self.canvas, fg_color="transparent")
        self.body._template_scroll_area = self
        self._window_id = self.canvas.create_window(
            (0, 0), window=self.body, anchor="nw"
        )
        self._scrollbar_visible = False
        self._sync_job = None
        self._last_size = (0, 0)

        self.overflow_button = ctk.CTkButton(
            self,
            text="…",
            width=24,
            height=24,
            corner_radius=7,
            fg_color=CARD_ALT,
            hover_color=CARD_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            font=font,
        )
        self.overflow_button.configure(
            command=lambda: overflow_command(self.overflow_button)
        )
        self.overflow_button.grid(row=0, column=1, sticky="e", padx=(4, 0))
        self.overflow_button.grid_remove()
        self._overflow_visible = False

        self.body.bind("<Configure>", self._schedule_sync, add="+")
        self.canvas.bind("<Configure>", self._on_canvas_configure, add="+")
        self._schedule_sync()

    def _on_canvas_configure(self, event) -> None:
        size = (event.width, event.height)
        if size == self._last_size:
            return
        self._last_size = size
        self._schedule_sync()

    def _schedule_sync(self, _event=None) -> None:
        if self._sync_job is None:
            self._sync_job = self.after_idle(self._sync_layout)

    def _sync_layout(self) -> None:
        self._sync_job = None
        if not self.winfo_exists():
            return
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        if width <= 1 or height <= 1:
            return
        content_width = self.body.winfo_reqwidth()
        window_height = max(self.body.winfo_reqheight(), height)
        self.canvas.itemconfigure(
            self._window_id, width=content_width, height=window_height
        )
        self.canvas.configure(
            scrollregion=(0, 0, content_width, window_height)
        )
        needs_scrollbar = content_width > width + 1
        hidden_templates = False
        if getattr(self.body, "_has_templates", False):
            templates_right = 0
            for child in self.body.winfo_children():
                if getattr(child, "_template_add_button", False):
                    continue
                templates_right = max(
                    templates_right,
                    child.winfo_x() + child.winfo_width(),
                )
            hidden_templates = templates_right > width + 1

        if needs_scrollbar != self._scrollbar_visible:
            self._scrollbar_visible = needs_scrollbar
            if needs_scrollbar:
                self.scrollbar.grid()
            else:
                self.scrollbar.grid_remove()
                self.canvas.xview_moveto(0.0)
            self._schedule_sync()
        if hidden_templates != self._overflow_visible:
            self._overflow_visible = hidden_templates
            if hidden_templates:
                self.overflow_button.grid()
            else:
                self.overflow_button.grid_remove()
            self._schedule_sync()

    def refresh(self) -> None:
        self._schedule_sync()

    def scroll_by(self, units: int) -> None:
        if self._scrollbar_visible and units:
            self.canvas.xview_scroll(units, "units")

    def destroy(self) -> None:
        if self._sync_job is not None:
            try:
                self.after_cancel(self._sync_job)
            except Exception:  # noqa: BLE001
                pass
            self._sync_job = None
        super().destroy()


class TemplateChip(ctk.CTkFrame):
    """One template button with an inline ellipsis and inline rename editor."""

    def __init__(
        self,
        master,
        template_id: str,
        name: str,
        active: bool,
        name_font,
        menu_font,
        on_select,
        on_menu,
        on_edit,
        on_rename,
        on_resized,
    ) -> None:
        super().__init__(
            master,
            width=66,
            height=24,
            corner_radius=7,
            border_width=1,
            border_color=BORDER,
            fg_color=CARD_ALT,
            bg_color=CARD,
            cursor="hand2",
        )
        self.template_id = template_id
        self.name = name
        self.name_font = name_font
        self.menu_font = menu_font
        self.display_font = self._apply_font_scaling(name_font)
        self.active = active
        self._on_select = on_select
        self._on_menu = on_menu
        self._on_edit = on_edit
        self._on_rename = on_rename
        self._on_resized = on_resized
        self._editing = False
        self._validating = False
        self._hover = False
        self._entry = None
        self.grid_propagate(False)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, minsize=22)

        self._name_label = tk.Label(
            self,
            text=name,
            bg=CARD_ALT,
            fg=TEXT,
            font=self.display_font,
            anchor="w",
            padx=0,
            pady=0,
            borderwidth=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._name_label.grid(row=0, column=0, sticky="nsew", padx=(7, 2), pady=2)
        self._menu_label = tk.Label(
            self,
            text="⋮",
            bg=CARD_ALT,
            fg=TEXT,
            font=menu_font,
            anchor="center",
            padx=0,
            pady=0,
            borderwidth=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._menu_label.grid(row=0, column=1, sticky="nsew", padx=(0, 7), pady=2)

        self._name_label.bind("<Button-1>", self._clicked_name)
        self._name_label.bind("<Double-Button-1>", self._double_clicked_name)
        self._menu_label.bind("<Button-1>", self._clicked_menu)
        for widget in (self, self._name_label, self._menu_label):
            widget.bind("<Enter>", self._entered, add="+")
            widget.bind("<Leave>", self._left, add="+")
        self._apply_style()

    def _total_width(self, name: str | None = None) -> int:
        text = self.name if name is None else name
        name_width = max(54, int(self.name_font.measure(text)) + 14)
        return name_width + 22

    def _content_insets(self, border: int) -> tuple[int, int]:
        scale = self._get_widget_scaling()
        inset_x = max(1, int(7 * scale))
        inset_y = max(1, int(max(border + 1, 2) * scale))
        return inset_x, inset_y

    def _apply_style(self) -> None:
        highlighted = self.active or self._hover or self._editing
        border = 2 if (self.active or self._editing) else 1
        outline = (
            TEMPLATE_ACTIVE_OUTLINE
            if (self.active or self._editing)
            else BORDER
        )
        background = CARD_HOVER if highlighted else CARD_ALT
        self.configure(
            width=self._total_width(),
            height=24,
            corner_radius=7,
            border_width=border,
            border_color=outline,
            fg_color=background,
        )
        inset_x, inset_y = self._content_insets(border)
        if not self._editing:
            self._name_label.grid_configure(padx=(inset_x, 2), pady=inset_y)
        self._menu_label.grid_configure(padx=(0, inset_x), pady=inset_y)
        if self._entry is not None:
            self._entry.grid_configure(padx=(inset_x, 2), pady=inset_y)
        self._name_label.configure(bg=background)
        self._menu_label.configure(bg=background)
        if self._entry is not None:
            self._entry.configure(bg=background)

    def set_active(self, active: bool) -> None:
        if self.active == active:
            return
        self.active = active
        self._apply_style()

    def _entered(self, _event=None) -> None:
        if not self._hover:
            self._hover = True
            self._apply_style()

    def _left(self, _event=None) -> None:
        if self._hover:
            self._hover = False
            self._apply_style()

    def _clicked_name(self, _event=None):
        self._on_select(self.template_id)
        return "break"

    def _double_clicked_name(self, _event=None):
        self._on_edit(self.template_id)
        return "break"

    def _clicked_menu(self, _event=None):
        self._on_menu(self.template_id, self)
        return "break"

    def start_edit(self) -> None:
        if self._editing:
            self._select_all()
            return
        self._editing = True
        self._name_label.grid_remove()
        self._entry = tk.Entry(
            self,
            bg=CARD_HOVER,
            fg=TEXT,
            insertbackground=TEXT,
            selectbackground=ACCENT,
            selectforeground=BG,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=self.display_font,
            exportselection=False,
        )
        self._entry.insert(0, self.name)
        self._entry.grid(row=0, column=0, sticky="nsew", padx=(7, 2), pady=2)
        self._entry.bind("<Return>", self._finish_edit)
        self._entry.bind("<Escape>", self._cancel_edit)
        self._entry.bind("<FocusOut>", self._focus_out)
        self._apply_style()
        self.after_idle(self._select_all)

    def _select_all(self) -> None:
        if self._entry is None or not self._editing:
            return
        try:
            self._entry.focus_set()
            self._entry.select_range(0, tk.END)
            self._entry.icursor(tk.END)
        except tk.TclError:
            pass

    def cancel_edit(self) -> None:
        if not self._editing:
            return
        self._end_edit()
        self._apply_style()

    def _cancel_edit(self, _event=None):
        self.cancel_edit()
        return "break"

    def _focus_out(self, _event=None):
        if self._validating:
            return "break"
        self.cancel_edit()
        return "break"

    def _finish_edit(self, _event=None):
        if not self._editing or self._entry is None:
            return "break"
        new_name = self._entry.get().strip()
        if not new_name:
            try:
                self._entry.bell()
                self._select_all()
            except tk.TclError:
                pass
            return "break"
        self._validating = True
        try:
            renamed = self._on_rename(self.template_id, new_name)
        finally:
            self._validating = False
        if not renamed:
            self._select_all()
            return "break"
        self.name = new_name
        self._name_label.configure(text=new_name)
        self._end_edit()
        self._apply_style()
        self._on_resized()
        return "break"

    def _end_edit(self) -> None:
        self._editing = False
        entry, self._entry = self._entry, None
        if entry is not None:
            entry.destroy()
        self._name_label.grid()


class Gui:
    def __init__(self, listen_port: int = 9100, rate: float = 72.0) -> None:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.listen_port = listen_port
        self.rate = rate
        self.path = os.environ.get("VRCAL_CUSTOM_OFFSETS") or os.path.join(
            data_dir(), "custom_offsets.json"
        )
        self.assets = os.path.join(os.path.dirname(__file__), "assets")
        self.icon_path = os.path.join(self.assets, "fbt_relay.ico")

        self.data = self._load_file()
        self._syncing = False
        self._pending_save = None
        self._closed = False
        self._tray_icon = None
        self._tray_actions = queue.SimpleQueue()
        self._tray_poll_job = None
        self._window_icon_handles: list[int] = []
        self._loaded_fonts: list[str] = []
        self._content_fit_job = None
        self._last_configure_size = None

        ctk.set_window_scaling(1.0)
        ctk.set_widget_scaling(1.0)
        self.root = ctk.CTk()
        self.root.title(APP_TITLE)
        self.root.configure(fg_color=BG)
        self.root.geometry(f"{NORMAL_WIDTH}x{NORMAL_HEIGHT}")
        self.root.minsize(1260, 560)
        self._tune_windows_resize()

        self.enabled_var = tk.BooleanVar(value=bool(self.data.get("enabled", True)))
        self.save_var = tk.StringVar(value="")

        self._settings = load_settings()
        self.language = normalize_language(self._settings.get("language"))
        self.language_var = tk.StringVar(value=LANGUAGES[self.language])
        self._template_store = template_store.load_store(self.language)
        self._templates = self._template_store.get("templates") or []
        self._active_template_id = self._template_store.get("active")
        self.template_strip: TemplateStrip | None = None
        self._template_chips: Dict[str, TemplateChip] = {}
        self._template_plus_button: ctk.CTkButton | None = None
        self._template_popup = None
        self.autostart_var = tk.BooleanVar(
            value=bool(self._settings.get("autostart", True))
        )
        self.tray_minimize_var = tk.BooleanVar(
            value=bool(self._settings.get("minimize_to_tray", True))
        )
        enabled = set(self._settings.get("roles") or [])
        self.role_vars: Dict[str, tk.BooleanVar] = {
            role: tk.BooleanVar(value=role in enabled) for role in TRACKER_ROLES
        }
        self.pos_scales: Dict[str, list[ctk.CTkSlider]] = {}
        self.pos_entries: Dict[str, list[tk.StringVar]] = {}
        self.rot_scales: Dict[str, list[ctk.CTkSlider]] = {}
        self.rot_entries: Dict[str, list[tk.StringVar]] = {}
        self.role_scroll_areas: Dict[str, RoleScrollArea] = {}
        self.role_status_canvases: Dict[str, tk.Canvas] = {}
        self.role_status_ovals: Dict[str, int] = {}
        self.role_title_labels: Dict[str, ctk.CTkLabel] = {}
        self._role_states: Dict[str, str] = {
            role: "never" for role in ROLE_ORDER
        }
        self._tracker_status_seen: set[str] = set()
        self._tracker_status_connected: set[str] = set()
        self._tracker_status_active = False
        self._tracker_status_job = None
        self.bridge_status_path = os.path.join(data_dir(), "bridge_status.json")
        self._tooltip_window = None
        self._tooltip_label = None
        self._tooltip_role = None

        self._load_bundled_fonts()
        self._create_fonts()
        self._load_icons()
        self._build()
        self._load_all_roles()
        self._refresh_role_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close)
        # A tag present only on the toplevel avoids handling every child Configure.
        self._resize_bindtag = f"FbtRelayRoot{id(self.root)}"
        self.root.bindtags((self._resize_bindtag,) + self.root.bindtags())
        self.root.bind_class(self._resize_bindtag, "<Configure>", self._on_root_configure)
        self.root.bind_all("<MouseWheel>", self._on_mouse_wheel, add="+")
        self.root.bind(
            "<Button-1>", lambda _event: self._close_template_popup(), add="+"
        )
        self.root.after(300, self._center_window)
        self.root.after(120, self._style_titlebar)
        self.root.after(100, self._poll_tracker_status)
        if not self.autostart_var.get():
            self.root.after(250, self._apply_saved_autostart)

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
        self._set_native_window_icons()
        self.root.after(150, self._set_native_window_icons)

    def _set_native_window_icons(self) -> None:
        """Load a DPI-sized HICON so Windows does not upscale the 16px titlebar icon."""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.LoadImageW.argtypes = [
                wintypes.HINSTANCE,
                wintypes.LPCWSTR,
                wintypes.UINT,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.UINT,
            ]
            user32.LoadImageW.restype = wintypes.HANDLE
            user32.SendMessageW.argtypes = [
                wintypes.HWND,
                wintypes.UINT,
                wintypes.WPARAM,
                wintypes.LPARAM,
            ]
            user32.SendMessageW.restype = ctypes.c_ssize_t
            user32.GetDpiForWindow.argtypes = [wintypes.HWND]
            user32.GetDpiForWindow.restype = wintypes.UINT

            frame = self.root.wm_frame()
            hwnd = int(frame, 16) if isinstance(frame, str) else int(frame)
            if not hwnd:
                return
            try:
                dpi = user32.GetDpiForWindow(hwnd) or 96
            except Exception:  # noqa: BLE001
                dpi = 96
            small_size = max(16, round(16 * dpi / 96))
            big_size = max(32, round(32 * dpi / 96))
            image_icon = 1
            load_from_file = 0x10
            wm_seticon = 0x80

            for icon_type, size in ((0, small_size), (1, big_size)):
                icon = user32.LoadImageW(
                    None, self.icon_path, image_icon, size, size, load_from_file
                )
                if icon:
                    user32.SendMessageW(hwnd, wm_seticon, icon_type, icon)
                    self._window_icon_handles.append(icon)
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

    def _on_root_configure(self, event=None) -> None:
        if self._closed or event is None or event.widget is not self.root:
            return
        self._hide_tooltip()
        self._close_template_popup()
        size = (event.width, event.height)
        if size == self._last_configure_size:
            return
        self._last_configure_size = size
        if self._content_fit_job is not None:
            self.root.after_cancel(self._content_fit_job)
        # Let the native resize/snap animation finish before reflowing the
        # (fairly large) CustomTkinter widget tree.  The old code additionally
        # rescaled every widget at this point, which made each maximize/restore
        # transition take seconds.  The layout below is fluid instead.
        state = self.root.state()
        if state in ("normal", "zoomed"):
            self._content_fit_job = self.root.after(120, self._fit_content)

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
        self.save_var.set(f"{self._t('Saved')} {time.strftime('%H:%M:%S')}")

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
            self._sync_active_template()
        except Exception as exc:  # noqa: BLE001
            self.save_var.set(self._t("Save failed: {error}", error=exc))

    # -- language ---------------------------------------------------------
    def _t(self, text: str, **values) -> str:
        return tr(self.language, text, **values)

    def _set_language(self, code: str) -> None:
        code = normalize_language(code)
        if code == self.language:
            self.language_var.set(LANGUAGES[code])
            return
        self.language = code
        self.language_var.set(LANGUAGES[code])
        self._settings["language"] = code
        try:
            save_settings(self._settings)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(
                APP_TITLE,
                self._t("Could not save language: {error}", error=exc),
            )
        self._update_tray_menu()
        self._rebuild_ui()

    def _on_language_selected(self, label: str) -> None:
        code = LANGUAGE_BY_LABEL.get(label)
        if code:
            self._set_language(code)

    def _rebuild_ui(self) -> None:
        if self._closed:
            return
        self.pos_scales.clear()
        self.pos_entries.clear()
        self.rot_scales.clear()
        self.rot_entries.clear()
        self.role_scroll_areas.clear()
        self.role_status_canvases.clear()
        self.role_status_ovals.clear()
        self.role_title_labels.clear()
        self._template_chips.clear()
        self._template_plus_button = None
        self.template_strip = None
        self._close_template_popup()
        self._destroy_tooltip()
        self.content.destroy()
        self._content_bounds = None
        self._build()
        self._load_all_roles()
        self._refresh_role_ui()
        self.root.update_idletasks()
        self._fit_content()

    # -- layout -----------------------------------------------------------
    def _build(self) -> None:
        content = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        self.content = content
        self._build_trackers_section(content)
        content.place(x=0, y=0, relwidth=1, relheight=1)

    def _fit_content(self) -> None:
        self._content_fit_job = None
        if self._closed:
            return
        width = max(1, self.root.winfo_width())
        height = max(1, self.root.winfo_height())
        bounds = (0, 0, width, height)
        if bounds != getattr(self, "_content_bounds", None):
            self._content_bounds = bounds
            # Use Tk pixel coordinates; CTk's place wrapper would scale them again.
            tk.Place.place_configure(
                self.content,
                x=0,
                y=0,
                width=width,
                height=height,
                relwidth=0,
                relheight=0,
            )

    def _card(self, parent: ctk.CTkBaseClass) -> ctk.CTkFrame:
        return ctk.CTkFrame(
            parent,
            fg_color=CARD,
            corner_radius=0,
            border_width=0,
        )

    # -- trackers / offsets -----------------------------------------------
    def _slider_row(
        self,
        parent: ctk.CTkBaseClass,
        role: str,
        kind: str,
        index: int,
    ) -> None:
        name, low, high, step = (POS_AXES if kind == "pos" else ROT_AXES)[index]
        name = self._t(name)
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=0, expand=True)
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
        palette = _role_palette(role)
        card_bg = palette["card"]
        card = ctk.CTkFrame(
            parent,
            fg_color=card_bg,
            corner_radius=14,
            border_width=1,
            border_color=palette["outline"],
        )
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=8, pady=(6, 1))
        status_canvas = tk.Canvas(
            head,
            width=18,
            height=18,
            bg=card_bg,
            highlightthickness=0,
            bd=0,
        )
        status_canvas.pack(side="left", padx=(0, 6))
        status_oval = status_canvas.create_oval(
            2,
            2,
            16,
            16,
            outline="",
            fill=TRACKER_STATUS_COLORS.get(
                self._role_states.get(role, "never"),
                TRACKER_STATUS_COLORS["never"],
            ),
        )
        self.role_status_canvases[role] = status_canvas
        self.role_status_ovals[role] = status_oval
        title_label = ctk.CTkLabel(
            head,
            text=self._t(ROLE_NAMES[role]),
            font=self.font_role_name,
            text_color=TEXT,
        )
        title_label.pack(side="left")
        self.role_title_labels[role] = title_label
        self._bind_role_tooltip(status_canvas, role)
        self._bind_role_tooltip(title_label, role)
        ctk.CTkButton(
            head,
            text=self._t("Reset"),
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
        offsets = ctk.CTkFrame(head, fg_color="transparent")
        offsets.pack(side="right", padx=(0, 6))
        ctk.CTkLabel(
            offsets,
            text=self._t("Offsets"),
            font=self.font_tiny,
            text_color=TEXT,
        ).pack(side="left", padx=(0, 4))
        ctk.CTkSwitch(
            offsets,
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
        ).pack(side="left")

        scroll = RoleScrollArea(
            card,
            background=card_bg,
        )
        scroll.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.role_scroll_areas[role] = scroll
        body = scroll.body
        for title, kind in (
            ("Position (cm)", "pos"),
            ("Rotation (°)", "rot"),
        ):
            ctk.CTkLabel(
                body, text=self._t(title), font=self.font_tiny, text_color=LABEL
            ).pack(anchor="w", padx=2, pady=(1, 0))
            for index in range(3):
                self._slider_row(
                    body,
                    role,
                    kind,
                    index,
                )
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
        card.pack(fill="both", expand=True)
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        for column in range(4):
            grid.grid_columnconfigure(column, weight=1, uniform="role")
        grid.grid_rowconfigure(0, minsize=42)
        grid.grid_rowconfigure(1, weight=1)
        grid.grid_rowconfigure(2, weight=1)

        right = ctk.CTkFrame(grid, fg_color="transparent")
        right.grid(
            row=0,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=(4, 4),
            pady=(6, 6),
        )
        language = ctk.CTkFrame(right, fg_color="transparent")
        language.pack(side="left", padx=(4, 0))
        ctk.CTkLabel(
            language,
            text=self._t("Language"),
            font=self.font_tiny,
            text_color=LABEL,
        ).pack(side="left", padx=(0, 4))
        ctk.CTkOptionMenu(
            language,
            values=list(LANGUAGES.values()),
            variable=self.language_var,
            command=self._on_language_selected,
            width=92,
            height=26,
            corner_radius=7,
            fg_color=CARD_ALT,
            button_color=CARD_ALT,
            button_hover_color=CARD_HOVER,
            dropdown_fg_color=CARD_ALT,
            dropdown_hover_color=CARD_HOVER,
            text_color=TEXT,
            dropdown_text_color=TEXT,
            font=self.font_tiny,
            dropdown_font=self.font_tiny,
        ).pack(side="left")
        ctk.CTkSwitch(
            right,
            text=self._t("Autostart FBT Relay"),
            variable=self.autostart_var,
            command=self._on_autostart_toggle,
            fg_color=BORDER,
            progress_color=ACCENT,
            button_color="#FFFFFF",
            button_hover_color="#E5E7EB",
            text_color=TEXT,
            font=self.font_small,
        ).pack(side="left", padx=(16, 0))
        ctk.CTkSwitch(
            right,
            text=self._t("Minimize to tray"),
            variable=self.tray_minimize_var,
            command=self._on_tray_minimize_toggle,
            fg_color=BORDER,
            progress_color=ACCENT,
            button_color="#FFFFFF",
            button_hover_color="#E5E7EB",
            text_color=TEXT,
            font=self.font_small,
        ).pack(side="left", padx=(16, 0))
        self.template_strip = TemplateStrip(
            right,
            self._show_template_overflow_menu,
            self.font_tiny,
        )
        self.template_strip.pack(
            side="left", fill="x", expand=True, padx=(16, 0)
        )
        right_controls = ctk.CTkFrame(right, fg_color="transparent")
        right_controls.pack(side="right")
        self._toolbar_button(
            right_controls, self._t("Reset All"), self._reset_all
        ).pack(side="left", padx=(4, 0))
        self._toolbar_button(
            right_controls, self._t("Import Offsets…"), self._import_offsets
        ).pack(side="left", padx=(4, 0))
        self._toolbar_button(
            right_controls, self._t("Export Offsets…"), self._export_offsets
        ).pack(side="left", padx=(4, 0))
        ctk.CTkSwitch(
            right_controls,
            text=self._t("Apply offsets"),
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
        self._render_templates()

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
        self._refresh_role_state(role)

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
        self._refresh_role_state(role)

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
        self._refresh_role_state(role)

    # -- roles ------------------------------------------------------------
    def _refresh_role_ui(self) -> None:
        self._refresh_tracker_states()

    def _on_role_toggle(self, *_args) -> None:
        roles = [role for role in TRACKER_ROLES if self.role_vars[role].get()]
        self._settings["roles"] = roles
        try:
            save_settings(self._settings)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(
                APP_TITLE,
                self._t("Could not save tracker roles: {error}", error=exc),
            )
        self._settings = load_settings()
        self._refresh_role_ui()

    # -- offset templates -------------------------------------------------
    def _save_template_store(self) -> bool:
        store = {
            "version": template_store.TEMPLATES_VERSION,
            "active": self._active_template_id,
            "templates": self._templates,
        }
        try:
            template_store.save_store(store)
            self._template_store = store
            return True
        except OSError as exc:
            messagebox.showerror(
                APP_TITLE,
                self._t("Could not save templates: {error}", error=exc),
                parent=self.root,
            )
            return False

    def _find_template(self, template_id: str) -> dict | None:
        for template in self._templates:
            if template.get("id") == template_id:
                return template
        return None

    def _render_templates(self) -> None:
        strip = self.template_strip
        if strip is None:
            return
        fraction = strip.canvas.xview()[0] if self._template_chips else 0.0
        for child in list(strip.body.winfo_children()):
            child.destroy()
        self._template_chips.clear()
        self._template_plus_button = None
        strip.body._has_templates = bool(self._templates)

        if not self._templates:
            ctk.CTkLabel(
                strip.body,
                text=self._t("No templates"),
                font=self.font_tiny,
                text_color=MUTED,
            ).pack(side="left", padx=(4, 0))
        else:
            for template in self._templates:
                template_id = template["id"]
                active = template_id == self._active_template_id
                chip = TemplateChip(
                    strip.body,
                    template_id,
                    template["name"],
                    active,
                    self.font_button,
                    self.font_tiny,
                    on_select=self._select_template,
                    on_menu=self._show_template_menu,
                    on_edit=self._rename_template,
                    on_rename=self._rename_template_inline,
                    on_resized=strip.refresh,
                )
                chip.pack(side="left", padx=(0, 3))
                self._template_chips[template_id] = chip

        plus_button = ctk.CTkButton(
            strip.body,
            text="+",
            width=24,
            height=24,
            corner_radius=7,
            fg_color=CARD_ALT,
            hover_color=CARD_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            font=self.font_tiny,
            command=self._create_template_from_current,
        )
        plus_button._template_add_button = True
        plus_button.pack(side="left", padx=(3, 0))
        self._template_plus_button = plus_button

        strip.refresh()
        if fraction > 0.0:
            self.root.after_idle(
                lambda f=fraction: self._scroll_templates_to(f)
            )

    def _scroll_templates_to(self, fraction: float) -> None:
        strip = self.template_strip
        if strip is None or self._closed:
            return
        try:
            strip.canvas.xview_moveto(fraction)
        except tk.TclError:
            pass

    def _ensure_template_visible(self, template_id: str) -> None:
        strip = self.template_strip
        chip = self._template_chips.get(template_id)
        if strip is None or chip is None:
            return

        def adjust() -> None:
            if strip is not self.template_strip or self._closed:
                return
            try:
                total = max(strip.body.winfo_reqwidth(), 1)
                width = strip.canvas.winfo_width()
                left = chip.winfo_x()
                right = left + chip.winfo_width()
                view_left, view_right = strip.canvas.xview()
                start = view_left * total
                end = view_right * total
                if left < start:
                    strip.canvas.xview_moveto(left / total)
                elif right > end:
                    strip.canvas.xview_moveto(max(0.0, (right - width) / total))
            except tk.TclError:
                pass

        strip.after_idle(adjust)

    def _hidden_templates(self) -> list[dict]:
        strip = self.template_strip
        if strip is None:
            return []
        total = max(strip.body.winfo_reqwidth(), 1)
        view_left, view_right = strip.canvas.xview()
        start = view_left * total
        end = view_right * total
        hidden = []
        for template in self._templates:
            chip = self._template_chips.get(template["id"])
            if chip is None:
                continue
            left = chip.winfo_x()
            right = left + chip.winfo_width()
            if left < start - 1 or right > end + 1:
                hidden.append(template)
        return hidden

    def _select_template(self, template_id: str) -> None:
        template = self._find_template(template_id)
        if template is None:
            return
        self._sync_active_template()
        self.data["offsets"] = template_store.copy_offsets(template["offsets"])
        self._active_template_id = template_id
        self._load_all_roles()
        self._schedule_save()
        if self._save_template_store():
            for chip_id, chip in self._template_chips.items():
                chip.set_active(chip_id == self._active_template_id)
            self._ensure_template_visible(template_id)

    def _next_template_name(self) -> str:
        used = {template["name"].casefold() for template in self._templates}
        for index in range(1, 10000):
            candidate = self._t("Preset {n}", n=index)
            if candidate.casefold() not in used:
                return candidate
        return self._t("Preset {n}", n=len(self._templates) + 1)

    def _create_template_from_current(self) -> None:
        template = template_store.new_template(
            self._next_template_name(), self.data["offsets"]
        )
        self._templates.append(template)
        self._active_template_id = template["id"]
        if not self._save_template_store():
            self._templates.pop()
            self._active_template_id = self._template_store.get("active")
            return
        self._render_templates()
        self.root.after_idle(lambda: self._scroll_templates_to(1.0))

    def _sync_active_template(self) -> None:
        if not self._active_template_id:
            return
        template = self._find_template(self._active_template_id)
        if template is None:
            return
        new_offsets = template_store.copy_offsets(self.data["offsets"])
        if new_offsets == template["offsets"]:
            return
        previous_offsets = template["offsets"]
        template["offsets"] = new_offsets
        if not self._save_template_store():
            template["offsets"] = previous_offsets

    def _rename_template(self, template_id: str) -> None:
        chip = self._template_chips.get(template_id)
        if chip is None:
            return
        for other_id, other in self._template_chips.items():
            if other_id != template_id:
                other.cancel_edit()
        self._ensure_template_visible(template_id)
        chip.start_edit()

    def _rename_template_inline(self, template_id: str, new_name: str) -> bool:
        template = self._find_template(template_id)
        new_name = (new_name or "").strip()
        if template is None or not new_name:
            return False
        if any(
            other["id"] != template_id
            and other["name"].casefold() == new_name.casefold()
            for other in self._templates
        ):
            messagebox.showerror(
                APP_TITLE,
                self._t("A template with this name already exists"),
                parent=self.root,
            )
            return False
        previous_name = template["name"]
        template["name"] = new_name
        if not self._save_template_store():
            template["name"] = previous_name
            return False
        return True

    def _delete_template(self, template_id: str) -> None:
        template = self._find_template(template_id)
        if template is None:
            return
        if not messagebox.askyesno(
            APP_TITLE,
            self._t("Delete template “{name}”?", name=template["name"]),
            parent=self.root,
        ):
            return
        old_templates = self._templates
        old_active = self._active_template_id
        self._templates = [
            item for item in self._templates if item["id"] != template_id
        ]
        if self._active_template_id == template_id:
            self._active_template_id = None
        if not self._save_template_store():
            self._templates = old_templates
            self._active_template_id = old_active
            return
        self._render_templates()

    def _close_template_popup(self) -> None:
        window, self._template_popup = self._template_popup, None
        if window is not None:
            try:
                window.destroy()
            except tk.TclError:
                pass

    def _invoke_popup_command(self, command) -> None:
        self._close_template_popup()
        self.root.after(0, command)

    def _show_app_popup(self, items, widget) -> None:
        self._close_template_popup()
        if not items:
            return
        window = tk.Toplevel(self.root)
        window.withdraw()
        window.overrideredirect(True)
        window.configure(bg=CARD_ALT)
        try:
            window.attributes("-topmost", True)
        except tk.TclError:
            pass
        self._template_popup = window

        label_width = max(
            (
                int(self.font_tiny.measure(label))
                for label, command in items
                if command is not None
            ),
            default=100,
        )
        menu_width = max(150, label_width + 34)
        inner_height = 4
        for _label, command in items:
            inner_height += 9 if command is None else 28

        frame = tk.Frame(
            window,
            bg=CARD_ALT,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
            bd=0,
        )
        frame.pack(fill="both", expand=True)
        inner = tk.Frame(
            frame, bg=CARD_ALT, width=menu_width, height=inner_height
        )
        inner.pack()
        inner.pack_propagate(False)

        y = 4
        for label, command in items:
            if command is None:
                tk.Frame(inner, bg=BORDER, height=1).place(
                    x=8, y=y, width=menu_width - 16
                )
                y += 9
                continue
            row = tk.Label(
                inner,
                text=label,
                anchor="w",
                bg=CARD_ALT,
                fg=TEXT,
                font=self.font_tiny,
                padx=10,
                pady=0,
                cursor="hand2",
            )
            row.place(x=4, y=y, width=menu_width - 8, height=28)
            row.bind("<Enter>", lambda _e, w=row: w.configure(bg=CARD_HOVER))
            row.bind("<Leave>", lambda _e, w=row: w.configure(bg=CARD_ALT))
            row.bind(
                "<Button-1>",
                lambda _e, c=command: self._invoke_popup_command(c),
            )
            y += 28

        window.update_idletasks()
        x = widget.winfo_rootx()
        y_pos = widget.winfo_rooty() + widget.winfo_height() + 4
        width = frame.winfo_reqwidth()
        height = frame.winfo_reqheight()
        x = max(4, min(x, self.root.winfo_screenwidth() - width - 4))
        y_pos = max(
            4, min(y_pos, self.root.winfo_screenheight() - height - 4)
        )
        window.geometry(f"+{x}+{y_pos}")
        window.deiconify()
        window.lift()
        try:
            window.focus_force()
        except tk.TclError:
            pass
        window.bind("<Escape>", lambda _e: self._close_template_popup())
        window.bind("<FocusOut>", lambda _e: self._close_template_popup())

    def _show_template_menu(self, template_id: str, widget) -> None:
        if self._find_template(template_id) is None:
            return
        self._show_app_popup(
            [
                (
                    self._t("Rename"),
                    lambda: self._rename_template(template_id),
                ),
                (
                    self._t("Delete"),
                    lambda: self._delete_template(template_id),
                ),
            ],
            widget,
        )

    def _show_template_overflow_menu(self, widget) -> None:
        hidden = self._hidden_templates()
        self._show_app_popup(
            [
                (
                    template["name"],
                    lambda t=template["id"]: self._select_template(t),
                )
                for template in hidden
            ],
            widget,
        )

    def _template_offsets_from_raw(self, raw) -> dict:
        if not isinstance(raw, dict):
            raise ValueError(self._t("Missing offsets object"))
        offsets = {}
        for role in ROLE_ORDER:
            entry = raw.get(role)
            if not isinstance(entry, dict):
                raise ValueError(self._t("{role} must be an object", role=role))
            offsets[role] = {
                "pos": self._offset_vector(
                    entry.get("pos", [0.0, 0.0, 0.0]), f"{role} pos"
                ),
                "rot": self._offset_vector(
                    entry.get("rot", [0.0, 0.0, 0.0]), f"{role} rot"
                ),
            }
        return offsets

    def _parse_templates_entries(self, entries) -> list[dict]:
        if not isinstance(entries, list):
            raise ValueError(self._t("Invalid templates file"))
        imported = []
        seen_ids: set[str] = set()
        seen_names: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError(self._t("Invalid templates file"))
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(self._t("Template name cannot be empty"))
            name = name.strip()
            key = name.casefold()
            if key in seen_names:
                raise ValueError(self._t("Template names must be unique"))
            seen_names.add(key)
            offsets = self._template_offsets_from_raw(entry.get("offsets"))
            template_id = entry.get("id")
            if (
                not isinstance(template_id, str)
                or not template_id.strip()
                or template_id in seen_ids
            ):
                template_id = None
            template = template_store.new_template(name, offsets, template_id)
            seen_ids.add(template["id"])
            imported.append(template)
        return imported

    # -- offsets import / export ------------------------------------------
    def _offset_vector(self, value, label: str) -> list[float]:
        if not isinstance(value, (list, tuple)) or len(value) != 3:
            raise ValueError(
                self._t("{label} must contain three numbers", label=label)
            )
        return [float(value[0]), float(value[1]), float(value[2])]

    def _export_offsets(self) -> None:
        path = filedialog.asksaveasfilename(
            title=self._t("Export offset settings"),
            defaultextension=".json",
            initialfile="fbt_relay_offsets.json",
            filetypes=[("JSON", "*.json"), (self._t("All files"), "*.*")],
        )
        if not path:
            return
        self._sync_active_template()
        payload = {
            "enabled": bool(self.enabled_var.get()),
            "offsets": self.data["offsets"],
            "templates": [
                {
                    "id": template["id"],
                    "name": template["name"],
                    "offsets": template_store.copy_offsets(template["offsets"]),
                }
                for template in self._templates
            ],
            "active_template": self._active_template_id,
        }
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, ensure_ascii=False)
        except OSError as exc:
            messagebox.showerror(
                APP_TITLE,
                self._t("Could not export offsets: {error}", error=exc),
            )
            return
        self.save_var.set(f"{self._t('Exported')} {time.strftime('%H:%M:%S')}")

    def _import_offsets(self) -> None:
        path = filedialog.askopenfilename(
            title=self._t("Import offset settings"),
            filetypes=[("JSON", "*.json"), (self._t("All files"), "*.*")],
        )
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
            if not isinstance(raw, dict):
                raise ValueError(self._t("JSON object expected"))
            source = raw.get("offsets", raw)
            if not isinstance(source, dict):
                raise ValueError(self._t("Missing offsets object"))
            new_offsets = {}
            for role in ROLE_ORDER:
                current = self.data["offsets"].get(role) or {
                    "pos": [0.0, 0.0, 0.0],
                    "rot": [0.0, 0.0, 0.0],
                }
                entry = source.get(role, current)
                if not isinstance(entry, dict):
                    raise ValueError(self._t("{role} must be an object", role=role))
                new_offsets[role] = {
                    "pos": self._offset_vector(entry.get("pos", current["pos"]), f"{role} pos"),
                    "rot": self._offset_vector(entry.get("rot", current["rot"]), f"{role} rot"),
                }
            enabled_value = bool(raw["enabled"]) if "enabled" in raw else None
            imported_templates = None
            active_template = None
            if "templates" in raw:
                imported_templates = self._parse_templates_entries(
                    raw.get("templates")
                )
                template_ids = {template["id"] for template in imported_templates}
                active_template = raw.get(
                    "active_template", raw.get("active")
                )
                if active_template not in template_ids:
                    active_template = None
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror(
                APP_TITLE,
                self._t("Could not import offsets: {error}", error=exc),
            )
            return
        if imported_templates is not None:
            old_templates = self._templates
            old_active = self._active_template_id
            self._templates = imported_templates
            self._active_template_id = active_template
            if not self._save_template_store():
                self._templates = old_templates
                self._active_template_id = old_active
                return
        if enabled_value is not None:
            self.enabled_var.set(enabled_value)
        self.data["offsets"] = new_offsets
        self._load_all_roles()
        self._save_file()
        self._sync_active_template()
        if imported_templates is not None:
            self._render_templates()
            if self._active_template_id:
                self._ensure_template_visible(self._active_template_id)
        self.save_var.set(f"{self._t('Imported')} {time.strftime('%H:%M:%S')}")

    def _on_enabled_toggle(self) -> None:
        self._schedule_save()
        self._refresh_tracker_states()

    def _on_mouse_wheel(self, event):
        widget = event.widget
        while widget is not None:
            area = getattr(widget, "_role_scroll_area", None)
            if area is not None:
                delta = getattr(event, "delta", 0)
                if delta:
                    units = -int(delta / 120)
                    if units == 0:
                        units = -1 if delta > 0 else 1
                    area.scroll_by(units)
                return "break"
            strip = getattr(widget, "_template_scroll_area", None)
            if strip is not None:
                delta = getattr(event, "delta", 0)
                if delta:
                    units = -int(delta / 120)
                    if units == 0:
                        units = -1 if delta > 0 else 1
                    strip.scroll_by(units)
                return "break"
            widget = getattr(widget, "master", None)
        return None

    # -- tracker status / tooltips ---------------------------------------
    def _bind_role_tooltip(self, widget, role: str) -> None:
        widget.bind(
            "<Enter>",
            lambda _event, w=widget, r=role: self._show_tooltip(w, r),
            add="+",
        )
        widget.bind("<Leave>", lambda _event: self._hide_tooltip(), add="+")

    def _ensure_tooltip(self) -> None:
        if self._tooltip_window is not None:
            return
        window = tk.Toplevel(self.root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        label = tk.Label(
            window,
            text="",
            bg="#15131C",
            fg=TEXT,
            font=self.font_small,
            padx=8,
            pady=4,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        label.pack()
        self._tooltip_window = window
        self._tooltip_label = label

    def _update_tooltip_text(self) -> None:
        if self._tooltip_label is None or self._tooltip_role is None:
            return
        state = self._role_states.get(self._tooltip_role, "never")
        try:
            self._tooltip_label.configure(text=self._t(TRACKER_STATUS_TEXT[state]))
        except tk.TclError:
            pass

    def _show_tooltip(self, widget, role: str) -> None:
        if self._closed:
            return
        self._ensure_tooltip()
        if self._tooltip_window is None or self._tooltip_label is None:
            return
        self._tooltip_role = role
        self._tooltip_label.configure(
            highlightbackground=ROLE_TOOLTIP_COLORS.get(role, BORDER)
        )
        self._update_tooltip_text()
        try:
            self._tooltip_window.update_idletasks()
            x = widget.winfo_rootx()
            y = widget.winfo_rooty() + widget.winfo_height() + 6
            width = self._tooltip_window.winfo_reqwidth()
            height = self._tooltip_window.winfo_reqheight()
            x = max(4, min(x, self.root.winfo_screenwidth() - width - 4))
            y = max(4, min(y, self.root.winfo_screenheight() - height - 4))
            self._tooltip_window.geometry(f"+{x}+{y}")
            self._tooltip_window.deiconify()
            self._tooltip_window.lift()
        except tk.TclError:
            self._destroy_tooltip()

    def _hide_tooltip(self) -> None:
        if self._tooltip_window is not None:
            try:
                self._tooltip_window.withdraw()
            except tk.TclError:
                pass
        self._tooltip_role = None

    def _destroy_tooltip(self) -> None:
        window, self._tooltip_window = self._tooltip_window, None
        self._tooltip_label = None
        self._tooltip_role = None
        if window is not None:
            try:
                window.destroy()
            except tk.TclError:
                pass

    def _role_has_offsets(self, role: str) -> bool:
        offset = self.data["offsets"].get(role) or {}
        for kind in ("pos", "rot"):
            for value in offset.get(kind) or ():
                try:
                    if abs(float(value)) > 1e-9:
                        return True
                except (TypeError, ValueError):
                    continue
        return False

    def _compute_role_state(self, role: str) -> str:
        if role not in self._tracker_status_seen:
            return "never"
        if role not in self._tracker_status_connected:
            return "lost"
        if not (self.enabled_var.get() and self.role_vars[role].get()):
            return "connected"
        return "applied" if self._role_has_offsets(role) else "connected"

    def _refresh_role_state(self, role: str) -> None:
        state = self._compute_role_state(role)
        self._role_states[role] = state
        canvas = self.role_status_canvases.get(role)
        oval = self.role_status_ovals.get(role)
        if canvas is not None and oval is not None:
            try:
                canvas.itemconfigure(oval, fill=TRACKER_STATUS_COLORS[state])
            except tk.TclError:
                pass
        if self._tooltip_role == role:
            self._update_tooltip_text()

    def _refresh_tracker_states(self) -> None:
        for role in ROLE_ORDER:
            self._refresh_role_state(role)

    def _poll_tracker_status(self) -> None:
        self._tracker_status_job = None
        if self._closed:
            return
        self._update_tracker_status_from_file()
        self._tracker_status_job = self.root.after(
            TRACKER_STATUS_POLL_MS, self._poll_tracker_status
        )

    def _update_tracker_status_from_file(self) -> None:
        status = None
        try:
            with open(self.bridge_status_path, encoding="utf-8") as fh:
                status = json.load(fh)
        except (OSError, ValueError, TypeError):
            status = None

        try:
            timestamp = float(status.get("time", 0.0)) if isinstance(status, dict) else 0.0
        except (TypeError, ValueError):
            timestamp = 0.0
        fresh = (
            isinstance(status, dict)
            and timestamp > 0.0
            and time.time() - timestamp <= TRACKER_STATUS_MAX_AGE
        )

        if fresh:
            trackers = status.get("trackers")
            if not isinstance(trackers, list):
                trackers = []
            seen = status.get("seen_roles")
            if not isinstance(seen, list):
                seen = trackers
            self._tracker_status_connected = {
                role for role in TRACKER_ROLES if role in trackers
            }
            self._tracker_status_seen = {
                role for role in TRACKER_ROLES if role in seen
            }
            self._tracker_status_seen.update(self._tracker_status_connected)
            self._tracker_status_active = True
        elif self._tracker_status_active:
            self._tracker_status_connected = set()
        else:
            self._tracker_status_seen = set()
            self._tracker_status_connected = set()
        self._refresh_tracker_states()

    def _apply_saved_autostart(self) -> None:
        if self._closed:
            return
        if self.autostart_var.get():
            return
        try:
            steamvr_setup.set_autostart_enabled(False)
        except Exception:  # noqa: BLE001 - never block application startup
            pass

    def _on_autostart_toggle(self) -> None:
        enabled = bool(self.autostart_var.get())
        previous = bool(self._settings.get("autostart", True))
        self._settings["autostart"] = enabled
        try:
            save_settings(self._settings)
        except Exception as exc:  # noqa: BLE001
            self._settings["autostart"] = previous
            self.autostart_var.set(previous)
            messagebox.showerror(
                APP_TITLE,
                self._t("Could not save autostart: {error}", error=exc),
                parent=self.root,
            )
            return
        try:
            steamvr_setup.set_autostart_enabled(enabled)
        except Exception as exc:  # noqa: BLE001
            self._settings["autostart"] = previous
            self.autostart_var.set(previous)
            try:
                save_settings(self._settings)
            except Exception:  # noqa: BLE001
                pass
            try:
                steamvr_setup.set_autostart_enabled(previous)
            except Exception:  # noqa: BLE001
                pass
            messagebox.showerror(
                APP_TITLE,
                self._t("Could not update autostart: {error}", error=exc),
                parent=self.root,
            )

    def _on_tray_minimize_toggle(self) -> None:
        enabled = bool(self.tray_minimize_var.get())
        previous = bool(self._settings.get("minimize_to_tray", True))
        self._settings["minimize_to_tray"] = enabled
        try:
            save_settings(self._settings)
        except Exception as exc:  # noqa: BLE001
            self._settings["minimize_to_tray"] = previous
            self.tray_minimize_var.set(previous)
            messagebox.showerror(
                APP_TITLE,
                self._t("Could not save minimize to tray: {error}", error=exc),
                parent=self.root,
            )

    def _reset_tracker(self, role: str) -> None:
        self.data["offsets"][role] = {
            "pos": [0.0, 0.0, 0.0],
            "rot": [0.0, 0.0, 0.0],
        }
        self._load_tracker(role)
        self._schedule_save()

    def _reset_all(self) -> None:
        if not messagebox.askyesno(
            APP_TITLE,
            self._t("Reset all tracker offsets to zero?\n\nThis cannot be undone."),
            parent=self.root,
        ):
            return
        for role in ROLE_ORDER:
            self.data["offsets"][role] = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
        self._load_all_roles()
        self._schedule_save()

    def _open_folder(self) -> None:
        try:
            os.startfile(os.path.dirname(self.path))
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(
                APP_TITLE,
                self._t("Could not open the folder: {error}", error=exc),
            )

    # -- lifecycle --------------------------------------------------------
    def _load_tray_image(self) -> Image.Image:
        for filename in ("fbt_relay.ico", "fbt_relay.png"):
            path = os.path.join(self.assets, filename)
            try:
                if os.path.isfile(path):
                    with Image.open(path) as image:
                        return image.convert("RGBA").copy()
            except Exception:  # noqa: BLE001 - try the next bundled asset
                continue
        return Image.new("RGBA", (64, 64), (45, 212, 191, 255))

    def _tray_menu(self):
        return pystray.Menu(
            pystray.MenuItem(self._t("Open FBT Relay"), self._tray_show, default=True),
            pystray.MenuItem(self._t("Exit"), self._tray_exit),
        )

    def _update_tray_menu(self) -> None:
        if self._tray_icon is None or pystray is None:
            return
        try:
            self._tray_icon.menu = self._tray_menu()
        except Exception:  # noqa: BLE001 - the tray icon may have stopped
            pass

    def _start_tray(self) -> None:
        if pystray is None:
            return
        try:
            self._tray_icon = pystray.Icon(
                "fbt_relay", self._load_tray_image(), APP_TITLE, self._tray_menu()
            )
            self._tray_icon.run_detached()
        except Exception:  # noqa: BLE001 - keep closing the window usable
            self._tray_icon = None
            return
        self._tray_poll_job = self.root.after(100, self._poll_tray_actions)

    def _stop_tray(self) -> None:
        if self._tray_poll_job is not None:
            try:
                self.root.after_cancel(self._tray_poll_job)
            except Exception:  # noqa: BLE001
                pass
            self._tray_poll_job = None
        icon, self._tray_icon = self._tray_icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:  # noqa: BLE001
                pass

    def _tray_show(self, icon=None, item=None) -> None:
        self._tray_actions.put("show")

    def _tray_exit(self, icon=None, item=None) -> None:
        self._tray_actions.put("exit")

    def _poll_tray_actions(self) -> None:
        self._tray_poll_job = None
        if self._closed:
            return
        while True:
            try:
                action = self._tray_actions.get_nowait()
            except queue.Empty:
                break
            if action == "show":
                self._show_window()
            elif action == "exit":
                self._close()
                return
        if self._tray_icon is not None and not self._closed:
            self._tray_poll_job = self.root.after(100, self._poll_tray_actions)

    def _on_window_close(self) -> None:
        if self._tray_icon is None or not self.tray_minimize_var.get():
            self._close()
            return
        self._hide_to_tray()

    def _hide_to_tray(self) -> None:
        if self._closed:
            return
        self._hide_tooltip()
        self._close_template_popup()
        if self._pending_save is not None:
            try:
                self.root.after_cancel(self._pending_save)
            except Exception:  # noqa: BLE001
                pass
            self._pending_save = None
        try:
            self._save_file()
            self._sync_active_template()
        except Exception as exc:  # noqa: BLE001
            self.save_var.set(self._t("Save failed: {error}", error=exc))
        self.root.withdraw()

    def _show_window(self) -> None:
        if self._closed:
            return
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.after(50, self.root.focus_force)
        except tk.TclError:
            pass

    def _close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._stop_tray()
        self._destroy_tooltip()
        self._close_template_popup()
        if self._tracker_status_job is not None:
            try:
                self.root.after_cancel(self._tracker_status_job)
            except Exception:  # noqa: BLE001
                pass
            self._tracker_status_job = None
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
            self._sync_active_template()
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
        self._start_tray()
        self.root.mainloop()


def main() -> None:
    Gui().run()


if __name__ == "__main__":
    main()
