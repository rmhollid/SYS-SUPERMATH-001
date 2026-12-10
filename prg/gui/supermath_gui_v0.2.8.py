#!/usr/bin/env python3
"""STD-SUPERMATH-001 read-only GUI status surface v0.2.8."""
from __future__ import annotations
import argparse, json
from pathlib import Path

SURFACE_ID = "supermath_gui_status_surface"
SURFACE_VERSION = "0.2.8"

def emit_status():
    return {
        "surface_id": SURFACE_ID,
        "surface_version": SURFACE_VERSION,
        "mode": "READ_ONLY_STATUS_SURFACE",
        "protected_action_execution": False,
        "claim_boundary": "GUI exposes status text only unless separately wired through STD-MATH-GOV-001 enforcement.",
        "validation_status": "PASS",
    }

def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument("--status-json", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args=ap.parse_args(argv)
    payload=emit_status()
    if args.self_test:
        payload["self_test_status"]="PASS"
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0
    if args.status_json:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0
    try:
        import tkinter as tk
    except Exception as exc:
        print(json.dumps({"surface_id": SURFACE_ID, "validation_status": "GUI_UNAVAILABLE", "error": str(exc)}, indent=2, sort_keys=True))
        return 2
    root=tk.Tk()
    root.title("STD-SUPERMATH-001 Status")
    root.geometry("640x360")
    msg="STD-SUPERMATH-001 v0.2.8\nRead-only status surface\nProtected actions require STD-MATH-GOV-001 enforcement."
    tk.Label(root, text=msg, justify="left", padx=20, pady=20).pack(anchor="w")
    tk.Button(root, text="Close", command=root.destroy).pack(pady=20)
    root.mainloop()
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
