"""Settings, paths and small shared helpers."""
import json
import logging
import os
import re
import subprocess

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get("AUTOPILOT_OUT", os.path.join(ROOT, "out"))
CONFIG_PATH = os.path.join(ROOT, "config.yaml")
TOPICS_PATH = os.path.join(ROOT, "topics.yaml")
PUBLISHED_PATH = os.path.join(ROOT, "published.json")

log = logging.getLogger("autopilot")


def setup_logging():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")


def load_config():
    with open(CONFIG_PATH) as f:
        cfg = yaml.safe_load(f)
    # environment overrides (handy for the GitHub "Run workflow" form)
    if os.environ.get("REVIEW_MODE", "").strip().lower() in ("1", "true", "yes", "on"):
        cfg["review_mode"] = True
    if os.environ.get("REVIEW_MODE", "").strip().lower() in ("0", "false", "no", "off"):
        cfg["review_mode"] = False
    return cfg


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def slugify(s, n=60):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s.lower()).strip("-")
    return s[:n].strip("-") or "episode"


def ffprobe_duration(path):
    try:
        return float(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).decode().strip())
    except Exception:
        return 0.0


def run(cmd, log_path=None):
    """Run a command; raise with stderr tail on failure."""
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if log_path:
        with open(log_path, "wb") as f:
            f.write(r.stderr)
    if r.returncode:
        raise RuntimeError(f"command failed ({r.returncode}): {' '.join(cmd[:6])}...\n{r.stderr.decode(errors='ignore')[-1500:]}")
    return r


FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/usr/share/fonts/TTF",
             os.path.join(ROOT, "assets")]


def font_path(bold=True):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for d in FONT_DIRS:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    raise FileNotFoundError("DejaVu fonts not found; install fonts-dejavu-core")
