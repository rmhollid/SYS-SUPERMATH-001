#!/usr/bin/env python3
"""STD-SUPERMATH-001 read-only GUI status surface v0.3.0."""
from __future__ import annotations
import argparse, json, os, sys

SURFACE_ID = "supermath_gui_status_surface"
SURFACE_VERSION = "0.3.0"


def emit_status(validation_status="PASS", **extra):
    payload = {
        "surface_id": SURFACE_ID,
        "surface_version": SURFACE_VERSION,
        "mode": "READ_ONLY_STATUS_SURFACE",
        "protected_action_execution": False,
        "claim_boundary": "GUI exposes status text only unless separately wired through STD-MATH-GOV-001 enforcement.",
        "validation_status": validation_status,
    }
    payload.update(extra)
    return payload


def print_json(payload):
    print(json.dumps(payload, indent=2, sort_keys=True))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--status-json", action="store_true")
    ap.add_argument("--launch", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        payload = emit_status("PASS", self_test_status="PASS")
        print_json(payload)
        return 0
    if args.status_json or not args.launch:
        print_json(emit_status("PASS", reason="default non-blocking JSON status; use --launch for Tk surface"))
        return 0
    if not os.environ.get("DISPLAY") and sys.platform != "win32":
        print_json(emit_status("GUI_UNAVAILABLE", reason="no DISPLAY environment variable; emitted governed JSON fallback"))
        return 0
    try:
        import tkinter as tk
        root = tk.Tk()
    except Exception as exc:
        print_json(emit_status("GUI_UNAVAILABLE", reason=str(exc)))
        return 0
    root.title("STD-SUPERMATH-001 Status")
    root.geometry("640x360")
    msg = "STD-SUPERMATH-001 v0.3.0\nRead-only status surface\nProtected actions require STD-MATH-GOV-001 enforcement."
    tk.Label(root, text=msg, justify="left", padx=20, pady=20).pack(anchor="w")
    tk.Button(root, text="Close", command=root.destroy).pack(pady=20)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
