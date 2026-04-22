"""
FanFrame — an OBS fan-art rotator.

Part of THROBS: Totally Handmade Red OBS Stuff — the umbrella brand for Red's
hand-crafted OBS scripts. "Yeah, I use THROBS for my stream."

Copyright (c) 2026 Red (RedSky7)
    Twitch: https://www.twitch.tv/redsky7
    GitHub: https://github.com/RedSky7

Licensed under the MIT License. See the LICENSE file distributed with this
script. In short: you may use, copy, modify and redistribute, commercially or
otherwise, **provided the above copyright notice is preserved in all copies
or substantial portions of the work**.

Serves two small web pages from http://127.0.0.1:<port>/ :
  /      -> the art image, crossfading on rotation
  /name  -> the artist name, styled via OBS script settings

Both pages sync to a server-side rotation clock, so the art and the name
change at the same moment even though they live in separate browser sources.

Filename convention: "Artist Name - anything.png"
  -> artist = "Artist Name"
Files without " - " use the full filename stem as the artist.

See README.md for the full manual (install, setup, every option explained).
"""

__brand__ = "THROBS"                                # the umbrella
__brand_long__ = "Totally Handmade Red OBS Stuff"
__product__ = "FanFrame"                            # this specific plugin
__version__ = "0.4.0"
__author__ = "Red"
__twitch_url__ = "https://www.twitch.tv/redsky7"
__github_url__ = "https://github.com/RedSky7"

import http.server
import json
import os
import random
import socketserver
import threading
import urllib.parse
from pathlib import Path

import obspython as obs

# --- State set from OBS script properties ---
fanart_folder = ""
port = 8765
interval_seconds = 20
fade_ms = 1200
order_mode = "shuffle"   # see ORDER_MODES below

# (display label, id) — id is what gets stored in the OBS setting.
# Keep "shuffle" first so it's the natural default.
ORDER_MODES = [
    ("Shuffle (every image once, then reshuffle)", "shuffle"),
    ("Spread by artist (avoid same artist back-to-back)", "spread_by_artist"),
    ("Pure random (may repeat)", "pure_random"),
    ("Alphabetical (A → Z)", "alphabetical"),
    ("Reverse alphabetical (Z → A)", "reverse_alphabetical"),
    ("Newest files first", "newest_first"),
    ("Oldest files first", "oldest_first"),
]
ORDER_MODE_IDS = {mid for _, mid in ORDER_MODES}

# Preset fonts shown in the OBS dropdown. Label == CSS font-family name.
# The last entry "__custom__" signals: use the custom text field value.
FONT_PRESETS = [
    "Segoe UI",
    "Arial",
    "Tahoma",
    "Verdana",
    "Calibri",
    "Trebuchet MS",
    "Georgia",
    "Times New Roman",
    "Palatino Linotype",
    "Courier New",
    "Consolas",
    "Century Gothic",
    "Comic Sans MS",
    "Impact",
]
FONT_CUSTOM_ID = "__custom__"

TEXT_ALIGNMENTS = [
    ("Left", "left"),
    ("Center", "center"),
    ("Right", "right"),
]
TEXT_ALIGN_IDS = {aid for _, aid in TEXT_ALIGNMENTS}

# Name styling
font_family = "Segoe UI"         # resolved family used in CSS
font_family_custom = ""           # raw value from the custom text field
font_size = 32
font_color_css = "rgba(58,42,92,1.000)"  # #3a2a5c
name_prefix = "by "
name_bold = True
name_shadow = True
text_align = "center"              # left / center / right

# --- Server state ---
httpd = None
server_thread = None
rotation_thread = None
stop_event = threading.Event()
server_lock = threading.Lock()

# Shared rotation state (guarded by state_lock)
state_lock = threading.Lock()
current = {"revision": 0, "file": None, "artist": None}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

CONTENT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


# ---------------- HTML pages ----------------

ART_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>FanFrame — art</title>
<style>
  html, body { margin:0; padding:0; width:100%; height:100%;
               background:transparent; overflow:hidden; }
  .stage { position:relative; width:100%; height:100%; }
  .slide { position:absolute; inset:0;
           display:flex; align-items:center; justify-content:center;
           opacity:0; transition: opacity __FADE_MS__ms ease-in-out; }
  .slide.active { opacity:1; }
  .slide img { max-width:100%; max-height:100%; object-fit:contain;
               border-radius:8px; }
</style></head>
<body><div class="stage" id="stage"></div>
<script>
  const FADE_MS = __FADE_MS__;
  const POLL_MS = 300;
  const stage = document.getElementById('stage');
  let lastRev = -1, currentEl = null;

  async function poll() {
    try {
      const r = await fetch('/current?t=' + Date.now());
      const d = await r.json();
      if (d.revision !== lastRev && d.file) {
        lastRev = d.revision;
        swapTo(d.file);
      }
    } catch (e) { /* ignore, try again */ }
  }
  function swapTo(file) {
    const slide = document.createElement('div');
    slide.className = 'slide';
    slide.innerHTML = '<img src="/img/' + encodeURIComponent(file) + '">';
    stage.appendChild(slide);
    requestAnimationFrame(() => {
      slide.classList.add('active');
      if (currentEl) {
        const old = currentEl;
        old.classList.remove('active');
        setTimeout(() => old.remove(), FADE_MS + 100);
      }
      currentEl = slide;
    });
  }
  poll();
  setInterval(poll, POLL_MS);
</script></body></html>
"""

NAME_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>FanFrame — name</title>
<style>
  html, body { margin:0; padding:0; width:100%; height:100%;
               background:transparent; overflow:hidden; }
  .stage { position:relative; width:100%; height:100%; }
  .slide { position:absolute; inset:0;
           display:flex; align-items:center;
           justify-content: __JUSTIFY__;
           text-align: __TEXT_ALIGN__;
           padding:0 12px; box-sizing:border-box;
           opacity:0; transition: opacity __FADE_MS__ms ease-in-out; }
  .slide.active { opacity:1; }
  .name {
    font-family: __FONT_FAMILY__, 'Segoe UI', Tahoma, sans-serif;
    font-size: __FONT_SIZE__px;
    color: __FONT_COLOR__;
    font-weight: __FONT_WEIGHT__;
    __TEXT_SHADOW__
    line-height: 1.15;
  }
</style></head>
<body><div class="stage" id="stage"></div>
<script>
  const FADE_MS = __FADE_MS__;
  const PREFIX = __PREFIX_JSON__;
  const POLL_MS = 300;
  const stage = document.getElementById('stage');
  let lastRev = -1, currentEl = null;

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({
      '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
    })[c]);
  }
  async function poll() {
    try {
      const r = await fetch('/current?t=' + Date.now());
      const d = await r.json();
      if (d.revision !== lastRev) {
        lastRev = d.revision;
        swapTo(d.artist || '');
      }
    } catch (e) {}
  }
  function swapTo(artist) {
    const slide = document.createElement('div');
    slide.className = 'slide';
    const text = artist ? (escapeHtml(PREFIX) + escapeHtml(artist)) : '';
    slide.innerHTML = '<div class="name">' + text + '</div>';
    stage.appendChild(slide);
    requestAnimationFrame(() => {
      slide.classList.add('active');
      if (currentEl) {
        const old = currentEl;
        old.classList.remove('active');
        setTimeout(() => old.remove(), FADE_MS + 100);
      }
      currentEl = slide;
    });
  }
  poll();
  setInterval(poll, POLL_MS);
</script></body></html>
"""


# ---------------- Folder / parsing ----------------

def parse_artist(filename):
    stem = Path(filename).stem
    if " - " in stem:
        return stem.split(" - ", 1)[0].strip()
    return stem.strip()


def list_images():
    folder = fanart_folder
    if not folder or not os.path.isdir(folder):
        return []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    items = []
    for name in names:
        full = os.path.join(folder, name)
        if not os.path.isfile(full):
            continue
        if Path(name).suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        items.append({"file": name, "artist": parse_artist(name)})
    return items


# ---------------- HTML rendering ----------------

def render_art_html():
    return ART_HTML.replace("__FADE_MS__", str(fade_ms))


def render_name_html():
    text_shadow = (
        "text-shadow: 0 2px 6px rgba(0,0,0,0.55), 0 0 2px rgba(0,0,0,0.4);"
        if name_shadow else ""
    )
    align = text_align if text_align in TEXT_ALIGN_IDS else "center"
    justify = {
        "left": "flex-start",
        "center": "center",
        "right": "flex-end",
    }[align]
    return (
        NAME_HTML
        .replace("__FADE_MS__", str(fade_ms))
        .replace("__FONT_FAMILY__", json_css_family(font_family))
        .replace("__FONT_SIZE__", str(font_size))
        .replace("__FONT_COLOR__", font_color_css)
        .replace("__FONT_WEIGHT__", "700" if name_bold else "400")
        .replace("__TEXT_SHADOW__", text_shadow)
        .replace("__JUSTIFY__", justify)
        .replace("__TEXT_ALIGN__", align)
        .replace("__PREFIX_JSON__", json.dumps(name_prefix))
    )


def json_css_family(fam):
    # Quote the family in CSS-safe form. Keep simple: wrap in quotes.
    safe = (fam or "Segoe UI").replace('"', "").replace("\\", "")
    return f"'{safe}'"


# ---------------- Rotation loop ----------------

def _mtime(name):
    try:
        return os.path.getmtime(os.path.join(fanart_folder, name))
    except OSError:
        return 0.0


def _spread_by_artist(items_by_file, last_shown):
    """
    Build a playback order that minimises back-to-back images by the same
    artist. Round-robin across artists, each round preferring artists with
    the most remaining files; the last-shown artist is deprioritised.
    """
    by_artist = {}
    for name, item in items_by_file.items():
        by_artist.setdefault(item["artist"], []).append(name)
    for group in by_artist.values():
        random.shuffle(group)

    last_artist = None
    if last_shown and last_shown in items_by_file:
        last_artist = items_by_file[last_shown]["artist"]

    result = []
    while any(by_artist.values()):
        candidates = [a for a, g in by_artist.items() if g]
        # Sort key: (is-last-artist flag, -remaining-files, random tiebreaker)
        # Non-last artists come first; among those, prefer the one with the
        # most remaining files to spread heavy artists evenly.
        candidates.sort(
            key=lambda a: (a == last_artist, -len(by_artist[a]), random.random())
        )
        chosen = candidates[0]
        result.append(by_artist[chosen].pop())
        last_artist = chosen
    return result


def build_queue(items_by_file, mode, last_shown):
    """Return the list of filenames to play in this cycle, per `mode`."""
    files = list(items_by_file.keys())  # alphabetical from list_images()

    if mode == "alphabetical":
        return files
    if mode == "reverse_alphabetical":
        return list(reversed(files))
    if mode == "newest_first":
        return sorted(files, key=_mtime, reverse=True)
    if mode == "oldest_first":
        return sorted(files, key=_mtime)
    if mode == "spread_by_artist":
        return _spread_by_artist(items_by_file, last_shown)
    # Default: "shuffle"
    random.shuffle(files)
    if (
        last_shown is not None
        and len(files) > 1
        and files[0] == last_shown
    ):
        swap_idx = random.randint(1, len(files) - 1)
        files[0], files[swap_idx] = files[swap_idx], files[0]
    return files


def rotation_loop():
    """
    Picks the next image every `interval_seconds`, according to `order_mode`.

    Queue-based modes play through every image once per cycle, then rebuild
    the queue. "pure_random" picks independently each tick and can repeat
    (but we avoid immediate back-to-back repeats when possible).
    """
    queue = []           # list of filenames still to play in current cycle
    last_shown = None    # most recently displayed filename

    while not stop_event.is_set():
        items = list_images()
        items_by_file = {it["file"]: it for it in items}

        chosen = None

        if items_by_file:
            if order_mode == "pure_random":
                candidates = list(items_by_file.keys())
                if last_shown in items_by_file and len(candidates) > 1:
                    candidates = [f for f in candidates if f != last_shown]
                name = random.choice(candidates)
                chosen = items_by_file[name]
            else:
                # Drop entries for files that disappeared from the folder
                queue = [f for f in queue if f in items_by_file]
                # Refill if exhausted
                if not queue:
                    queue = build_queue(items_by_file, order_mode, last_shown)
                if queue:
                    name = queue.pop(0)
                    chosen = items_by_file[name]

        if chosen:
            with state_lock:
                current["revision"] = current["revision"] + 1
                current["file"] = chosen["file"]
                current["artist"] = chosen["artist"]
            last_shown = chosen["file"]
        else:
            # Folder empty — clear the display
            with state_lock:
                if current["file"] is not None:
                    current["revision"] = current["revision"] + 1
                    current["file"] = None
                    current["artist"] = None
            last_shown = None
            queue = []

        stop_event.wait(max(1, interval_seconds))


# ---------------- HTTP handler ----------------

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send_bytes(self, status, content_type, data, cache=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if not cache:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path

        if path in ("/", "/index.html", "/art"):
            self._send_bytes(200, "text/html; charset=utf-8",
                             render_art_html().encode("utf-8"))
            return

        if path == "/name":
            self._send_bytes(200, "text/html; charset=utf-8",
                             render_name_html().encode("utf-8"))
            return

        if path == "/current":
            with state_lock:
                body = json.dumps(dict(current)).encode("utf-8")
            self._send_bytes(200, "application/json", body)
            return

        if path.startswith("/img/"):
            raw = urllib.parse.unquote(path[len("/img/"):])
            safe = os.path.basename(raw)
            if safe != raw or not safe:
                self.send_error(400, "Bad path")
                return
            if not fanart_folder:
                self.send_error(404, "Folder not configured")
                return
            full = os.path.join(fanart_folder, safe)
            if not os.path.isfile(full):
                self.send_error(404, "Not found")
                return
            ext = Path(safe).suffix.lower()
            ctype = CONTENT_TYPES.get(ext, "application/octet-stream")
            try:
                with open(full, "rb") as f:
                    data = f.read()
            except OSError:
                self.send_error(500, "Read error")
                return
            self._send_bytes(200, ctype, data, cache=True)
            return

        self.send_error(404, "Not found")


class ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


# ---------------- Start / stop ----------------

def _start_everything_locked():
    global httpd, server_thread, rotation_thread
    try:
        httpd = ThreadingServer(("127.0.0.1", port), Handler)
    except OSError as e:
        print(f"[throbs/fanframe] cannot bind 127.0.0.1:{port} — {e}")
        httpd = None
        return
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()

    stop_event.clear()
    rotation_thread = threading.Thread(target=rotation_loop, daemon=True)
    rotation_thread.start()

    print(f"[throbs/fanframe] serving http://127.0.0.1:{port}  "
          f"(art: /, name: /name)  folder={fanart_folder or '(unset)'}")


def _stop_everything_locked():
    global httpd, server_thread, rotation_thread
    stop_event.set()
    if httpd is not None:
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception as e:
            print(f"[throbs/fanframe] stop error: {e}")
        httpd = None
    server_thread = None
    rotation_thread = None


def start_server():
    with server_lock:
        _stop_everything_locked()
        _start_everything_locked()


def stop_server():
    with server_lock:
        _stop_everything_locked()


# ---------------- OBS integration ----------------

def _color_int_to_css(color_int):
    # OBS stores colors as 0xAABBGGRR (little-endian RGBA)
    r = color_int & 0xFF
    g = (color_int >> 8) & 0xFF
    b = (color_int >> 16) & 0xFF
    a = (color_int >> 24) & 0xFF
    if a == 0:
        a = 255  # treat fully-transparent as opaque — avoids invisible text
    return f"rgba({r},{g},{b},{a/255:.3f})"


def script_description():
    return (
        f"<b>{__product__}</b> — fan-art rotator "
        f"&nbsp;<span style='opacity:0.6'>v{__version__}</span><br>"
        f"part of <b>{__brand__}</b> "
        f"<i>({__brand_long__})</i> by <b>{__author__}</b><br><br>"
        "Cycles images from a folder across two browser sources:"
        "<br>&nbsp;&nbsp;• <code>/</code> — the art, crossfading"
        "<br>&nbsp;&nbsp;• <code>/name</code> — the artist name"
        "<br><br>Filename convention: "
        "<code>Artist Name - title.png</code><br>"
        "After changing font or alignment settings, click 'Refresh' on the "
        "name browser source to pick them up."
        "<hr>"
        f"<small>Copyright © 2026 {__author__} (RedSky7) — "
        "licensed under the MIT License (attribution required).<br>"
        f"Twitch: <a href='{__twitch_url__}'>{__twitch_url__}</a><br>"
        f"GitHub: <a href='{__github_url__}'>{__github_url__}</a></small>"
    )


def script_properties():
    props = obs.obs_properties_create()

    obs.obs_properties_add_path(
        props, "fanart_folder", "Fanart folder",
        obs.OBS_PATH_DIRECTORY, "", None,
    )
    obs.obs_properties_add_int(props, "port", "Port", 1024, 65535, 1)
    obs.obs_properties_add_int_slider(
        props, "interval_seconds", "Seconds per image", 5, 120, 1,
    )
    obs.obs_properties_add_int_slider(
        props, "fade_ms", "Crossfade (ms)", 200, 4000, 50,
    )
    order_prop = obs.obs_properties_add_list(
        props, "order_mode", "Shuffle pattern",
        obs.OBS_COMBO_TYPE_LIST, obs.OBS_COMBO_FORMAT_STRING,
    )
    for label, mid in ORDER_MODES:
        obs.obs_property_list_add_string(order_prop, label, mid)

    # --- Artist name styling ---
    obs.obs_properties_add_text(
        props, "name_prefix", "Name prefix (e.g. 'by ')", obs.OBS_TEXT_DEFAULT,
    )

    # Font family dropdown (presets) + custom override field.
    font_prop = obs.obs_properties_add_list(
        props, "font_family", "Font",
        obs.OBS_COMBO_TYPE_LIST, obs.OBS_COMBO_FORMAT_STRING,
    )
    for name in FONT_PRESETS:
        obs.obs_property_list_add_string(font_prop, name, name)
    obs.obs_property_list_add_string(
        font_prop, "Custom… (use the text field below)", FONT_CUSTOM_ID,
    )
    obs.obs_properties_add_text(
        props, "font_family_custom",
        "Custom font name (only used when 'Custom…' is selected above)",
        obs.OBS_TEXT_DEFAULT,
    )

    obs.obs_properties_add_int_slider(
        props, "font_size", "Font size (px)", 10, 200, 1,
    )
    obs.obs_properties_add_color(props, "font_color", "Font colour")
    obs.obs_properties_add_bool(props, "name_bold", "Bold")
    obs.obs_properties_add_bool(props, "name_shadow", "Drop shadow on text")

    align_prop = obs.obs_properties_add_list(
        props, "text_align", "Text alignment",
        obs.OBS_COMBO_TYPE_LIST, obs.OBS_COMBO_FORMAT_STRING,
    )
    for label, aid in TEXT_ALIGNMENTS:
        obs.obs_property_list_add_string(align_prop, label, aid)

    return props


def script_defaults(settings):
    obs.obs_data_set_default_int(settings, "port", 8765)
    obs.obs_data_set_default_int(settings, "interval_seconds", 20)
    obs.obs_data_set_default_int(settings, "fade_ms", 1200)
    obs.obs_data_set_default_string(settings, "order_mode", "shuffle")

    obs.obs_data_set_default_string(settings, "name_prefix", "by ")
    obs.obs_data_set_default_string(settings, "font_family", "Segoe UI")
    obs.obs_data_set_default_string(settings, "font_family_custom", "")
    obs.obs_data_set_default_int(settings, "font_size", 32)
    # ABGR: 0xAA_BB_GG_RR => purple #3a2a5c opaque
    obs.obs_data_set_default_int(settings, "font_color", 0xFF5C2A3A)
    obs.obs_data_set_default_bool(settings, "name_bold", True)
    obs.obs_data_set_default_bool(settings, "name_shadow", True)
    obs.obs_data_set_default_string(settings, "text_align", "center")


def script_update(settings):
    global fanart_folder, port, interval_seconds, fade_ms, order_mode
    global font_family, font_family_custom, font_size, font_color_css
    global name_prefix, name_bold, name_shadow, text_align

    fanart_folder = obs.obs_data_get_string(settings, "fanart_folder")
    port = obs.obs_data_get_int(settings, "port")
    interval_seconds = obs.obs_data_get_int(settings, "interval_seconds")
    fade_ms = obs.obs_data_get_int(settings, "fade_ms")
    mode = obs.obs_data_get_string(settings, "order_mode")
    order_mode = mode if mode in ORDER_MODE_IDS else "shuffle"

    name_prefix = obs.obs_data_get_string(settings, "name_prefix")

    # Font: resolve dropdown + optional custom override.
    font_choice = obs.obs_data_get_string(settings, "font_family") or "Segoe UI"
    font_family_custom = obs.obs_data_get_string(settings, "font_family_custom")
    if font_choice == FONT_CUSTOM_ID:
        font_family = font_family_custom.strip() or "Segoe UI"
    else:
        font_family = font_choice

    font_size = obs.obs_data_get_int(settings, "font_size")
    font_color_css = _color_int_to_css(obs.obs_data_get_int(settings, "font_color"))
    name_bold = obs.obs_data_get_bool(settings, "name_bold")
    name_shadow = obs.obs_data_get_bool(settings, "name_shadow")

    align = obs.obs_data_get_string(settings, "text_align")
    text_align = align if align in TEXT_ALIGN_IDS else "center"

    start_server()


def script_load(settings):
    # script_update is called right after with current settings
    pass


def script_unload():
    stop_server()
