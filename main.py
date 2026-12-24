"""Published entrypoint: research API plus the built desk UI."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "nifty500_desk" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

_spec = importlib.util.spec_from_file_location("desk_backend", BACKEND / "main.py")
if _spec is None or _spec.loader is None:
    raise RuntimeError("Could not load the desk API")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
app = _mod.app
