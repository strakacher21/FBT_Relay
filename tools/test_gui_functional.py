"""Isolated smoke test for the redesigned GUI data/edit behaviour."""
from __future__ import annotations

import json
import os
import shutil
import tempfile

tmp = tempfile.mkdtemp(prefix="fbt-relay-gui-test-")
os.environ["APPDATA"] = os.path.join(tmp, "appdata")
os.environ["VRCAL_CUSTOM_OFFSETS"] = os.path.join(tmp, "custom_offsets.json")
os.environ["VRCAL_PROPORTIONS"] = os.path.join(tmp, "imported-proportions.json")

import fbt_relay.gui as gui  # noqa: E402


def main() -> None:
    source = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fbt_relay", "default_body_proportions.json")
    picked = os.path.join(tmp, "body-proportions.json")
    shutil.copyfile(source, picked)
    app = gui.Gui()
    try:
        app.root.withdraw()
        assert app.props_reset_button.cget("text") == "Reset"
        app.root.update()

        role = "LEFT_ELBOW"
        was = bool(app.role_vars[role].get())
        app.role_vars[role].set(not was)
        app._on_role_toggle()
        assert app.enabled_count_var.get().endswith("/8")
        app.role_vars[role].set(was)
        app._on_role_toggle()

        assert set(app.pos_scales) == set(app.role_vars)
        assert all(len(app.pos_scales[r]) == 3 for r in app.role_vars)
        assert all(len(app.rot_scales[r]) == 3 for r in app.role_vars)
        app.pos_scales["WAIST"][0].set(25.0)
        app._on_slider("WAIST", "pos", 0)
        assert abs(app.data["offsets"]["WAIST"]["pos"][0] - 0.25) < 1e-9
        app.pos_entries["WAIST"][0].set("12.5")
        assert abs(app.data["offsets"]["WAIST"]["pos"][0] - 0.125) < 1e-9
        app._save_file()
        with open(os.environ["VRCAL_CUSTOM_OFFSETS"], encoding="utf-8") as fh:
            saved = json.load(fh)
        assert abs(saved["offsets"]["WAIST"]["pos"][0] - 0.125) < 1e-9

        exported = os.path.join(tmp, "exported_offsets.json")
        gui.filedialog.asksaveasfilename = lambda **kwargs: exported
        app._export_offsets()
        with open(exported, encoding="utf-8") as fh:
            exported_data = json.load(fh)
        assert abs(exported_data["offsets"]["WAIST"]["pos"][0] - 0.125) < 1e-9

        app._reset_all()
        assert app.data["offsets"]["WAIST"]["pos"][0] == 0.0
        gui.filedialog.askopenfilename = lambda **kwargs: (
            exported if kwargs.get("title") == "Import offset settings" else picked
        )
        gui.messagebox.showinfo = lambda *args, **kwargs: None
        gui.messagebox.showerror = lambda *args, **kwargs: None
        gui.messagebox.askyesno = lambda *args, **kwargs: True
        app._import_offsets()
        assert abs(app.data["offsets"]["WAIST"]["pos"][0] - 0.125) < 1e-9
        assert abs(float(app.pos_entries["WAIST"][0].get()) - 12.5) < 1e-6

        app._import_proportions()
        assert os.path.exists(app.proportions_path)
        assert app.proportions_var.get() == "Imported"
        app._reset_proportions()
        assert not os.path.exists(app.proportions_path)
        assert app.proportions_var.get() == "Built-in"

        app.pos_scales["WAIST"][0].set(49.5)
        app._nudge("WAIST", "pos", 0, 1.0)
        assert abs(app.data["offsets"]["WAIST"]["pos"][0] - 0.50) < 1e-9
        app._nudge("WAIST", "pos", 0, 1.0)
        assert abs(app.data["offsets"]["WAIST"]["pos"][0] - 0.50) < 1e-9
        app.rot_scales["WAIST"][1].set(0.0)
        app._nudge("WAIST", "rot", 1, 1.0)
        assert abs(app.data["offsets"]["WAIST"]["rot"][1] - 1.0) < 1e-9
    finally:
        app._close()
        shutil.rmtree(tmp, ignore_errors=True)
    print("functional gui ok")


if __name__ == "__main__":
    main()
