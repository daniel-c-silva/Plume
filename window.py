import os
import sys
import logging
from pathlib import Path
import webview

# Set to False for packaged builds after `npm run build`
DEV = False

LOG_DIR = Path.home() / "Library" / "Logs" / "Plume"
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=str(LOG_DIR / "launch.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

def resolve_dist_index() -> str:
    candidates = []

    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        # macOS .app bundle: Contents/MacOS -> Contents/Resources/...
        candidates.append(exe_dir.parent / "Resources" / "frontend" / "Plume" / "dist" / "index.html")
        if hasattr(sys, "_MEIPASS"):
            meipass = Path(sys._MEIPASS)
            candidates.append(meipass / "frontend" / "Plume" / "dist" / "index.html")
            candidates.append(meipass / "dist" / "index.html")

    here = Path(__file__).resolve().parent
    candidates.append(here / "frontend" / "Plume" / "dist" / "index.html")

    for candidate in candidates:
        if candidate.exists():
            logging.info("Using bundled index.html: %s", candidate)
            return str(candidate)

    logging.error("Could not find index.html. Checked: %s", candidates)
    return str(candidates[0])

if DEV:
    URL = "http://localhost:5173"
else:
    URL = resolve_dist_index()

STORAGE = os.path.expanduser("~/.plume-data")
DEBUG = os.environ.get("PLUME_DEBUG") == "1"

webview.create_window("Plume", URL, width=420, height=760, min_size=(360, 600))
webview.start(
    private_mode=False,
    storage_path=STORAGE,
    http_server=not DEV,
    debug=DEBUG,
)
