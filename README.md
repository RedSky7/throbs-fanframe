# THROBS FanFrame

**Totally Handmade Red OBS Stuff**

FanFrame rotates fan art on your stream with a crossfade and shows the artist's name alongside it. You point it at a folder, name your files properly, and it handles the rest. It runs as a single Python script inside OBS — no installs, no dependencies, no nonsense.

It serves two local web pages: one for the art, one for the artist name. You add both as browser sources in OBS and position them wherever you want. They stay in sync automatically.

Part of [THROBS](https://github.com/RedSky7) — a collection of OBS scripts I make. FanFrame is the first one.

---

## What you need

- **Windows 10/11** (works on mac/linux too but the install steps below are for Windows)
- **OBS Studio 28+** — [obsproject.com](https://obsproject.com)
- **Python 3.6–3.11 (64-bit)** — 3.11 recommended
- A folder of fan art images (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`)

---

## Installation

### 1. Install Python

OBS doesn't ship with Python, so you need it installed separately.

1. Go to [python.org/downloads](https://python.org/downloads)
2. Grab **Python 3.11.x** → "Windows installer (64-bit)"
3. Run the installer. **Tick "Add python.exe to PATH"** — this is the step everyone skips and then wonders why nothing works.
4. Click "Install Now"
5. Note down where it installed. Default is usually:
   ```
   C:\Users\YourName\AppData\Local\Programs\Python\Python311
   ```

Already have Python? Open PowerShell, run `python --version`. If it says 3.6–3.11, skip this step.

### 2. Point OBS at Python

You only need to do this once.

1. OBS → **Tools → Scripts**
2. Click the **Python Settings** tab
3. **Browse** to your Python folder (the one containing `python.exe`, not `python.exe` itself)
4. You should see "Loaded Python Version: 3.11" appear. If nothing shows up, you picked the wrong folder.

### 3. Load the script

1. Download `throbs_fanframe.py` from the repo (or clone it)
2. Put it somewhere permanent — e.g. `C:\StreamAssets\THROBS\throbs_fanframe.py`
3. OBS → **Tools → Scripts** → click the **+** button bottom-left
4. Browse to `throbs_fanframe.py`, open it
5. It shows up in the list on the left, settings on the right

Open the **Script Log** (button at the bottom). You should see:

```
[throbs/fanframe] serving http://127.0.0.1:8765  (art: /, name: /name)  folder=(unset)
```

That means it's running. If you see `cannot bind` or nothing at all, check [Troubleshooting](#troubleshooting).

### 4. Set up your fan art folder

Create a folder anywhere. Something like `C:\StreamAssets\fanart\`.

**File naming matters.** The format is:

```
Artist Name - whatever you want.png
```

Everything before ` - ` (space dash space) becomes the artist credit. Everything after is ignored — use it however you want.

Good:
```
Nova - ezzie_thebat_vt doodle.png
ezzie_thebat_vt - self portrait.png → shows "by ezzie_thebat_vt"
Kiri - halloween witch.webp
Pixelpuff - fanart 2026-03.gif
@nova_art - pumpkin bat.png         → shows "by @nova_art"
```

Bad:
```
image1.png              → no artist, whole filename shows as the name
Nova-art.png            → no spaces around the dash, same problem
Nova_halloween.png      → underscore isn't the separator
```

Back in OBS, in the FanFrame settings panel, set **Fan-art folder** to your folder. The script log should update to show the real path.

#### Supported file types

FanFrame picks up the following image formats:

| Format | Extension | Notes |
|---|---|---|
| PNG | `.png` | Best for art with transparency or sharp lines. Most common choice. |
| JPEG | `.jpg`, `.jpeg` | Smaller files, no transparency. Fine for photos or painterly stuff. |
| GIF | `.gif` | Animated GIFs will play in the browser source. Static GIFs work too. |
| WebP | `.webp` | Modern format, good compression. Most browsers (and OBS) handle it fine. |

Anything else in the folder (`.psd`, `.bmp`, `.svg`, `.txt`, random files) is silently ignored.

### 5. Add the browser sources

FanFrame uses two separate browser sources — one for the image, one for the name. This lets you put them anywhere independently.

**Quick sanity check:** before messing with OBS, open these in a normal browser:
- `http://127.0.0.1:8765/` → should show art cycling
- `http://127.0.0.1:8765/name` → should show names cycling

If those work, OBS will too.

**Art source:**
1. In your scene, **+** → Browser → name it "FanFrame — art"
2. URL: `http://127.0.0.1:8765/`
3. Set Width/Height to roughly match the area on your layout where the art goes
4. Leave "Shutdown source when not visible" **unchecked** (otherwise it resets every scene switch)
5. Position it where you want

**Name source:**
1. **+** → Browser → name it "FanFrame — name"
2. URL: `http://127.0.0.1:8765/name`
3. Width ~600, Height ~80 (or 2× your font size)
4. Same "shutdown" advice as above
5. Position it — background is transparent so it layers over anything

Done. Go live.

---

## All settings

Everything lives under **Tools → Scripts → FanFrame** in the right-hand panel.

### Server

| Setting | What it does |
|---|---|
| **Fan-art folder** | The folder FanFrame watches. Change it any time — picks up new files next cycle. |
| **Port** | Default `8765`. Only change if something else uses that port. If you do, update both browser source URLs too. |

### Rotation

| Setting | What it does |
|---|---|
| **Seconds per image** | How long each piece shows. 5–120s, default 20. |
| **Crossfade (ms)** | Length of the fade transition. 200–4000ms, default 1200. Lower = snappier, higher = dreamier. |
| **Shuffle pattern** | How the next image is picked. See below. |

### Shuffle patterns

| Pattern | What it does |
|---|---|
| **Shuffle** (default) | Plays every image once in random order, then reshuffles. No back-to-back repeats across cycles. |
| **Spread by artist** | Like shuffle, but spaces out artists who submitted lots of pieces so one person doesn't dominate a run. |
| **Pure random** | True random each tick. Can repeat (but not back-to-back). Chaos mode. |
| **Alphabetical (A→Z)** | Sorted by filename. Predictable — good for testing. |
| **Reverse alphabetical (Z→A)** | Same but backwards. |
| **Newest files first** | Sorted by file modified time, newest first. Great after a fresh drop of art. |
| **Oldest files first** | Opposite. |

### Artist name styling

| Setting | What it does |
|---|---|
| **Name prefix** | Text before the name, e.g. `by ` (note the trailing space). Leave blank for just the name. |
| **Font** | Dropdown of common fonts. Pick "Custom…" to use your own. |
| **Custom font name** | Only active when Font is "Custom…". Type the exact font family name. Font must be installed on your PC. |
| **Font size (px)** | 10–200, default 32. |
| **Font colour** | Colour picker. |
| **Bold** | Toggle. |
| **Drop shadow** | Adds a text shadow for readability on busy backgrounds. |
| **Text alignment** | Left / Center / Right. |

**After changing any styling setting**, right-click the "FanFrame — name" browser source → **Refresh**. Rotation settings (folder, interval, pattern) apply immediately without a refresh.

---

## Updating art mid-stream

- **Drop a new file in the folder** → it joins the next rotation automatically
- **Rename or delete a file** → picked up next cycle
- **Change the shuffle pattern** → current image finishes its timer, then the new order kicks in

No reloads needed.

---

## Troubleshooting

**Script won't load / script log is empty**
OBS can't find Python. Go back to Tools → Scripts → Python Settings and re-check the path. It needs to point to the folder containing `python.exe`.

**`cannot bind 127.0.0.1:8765`**
Something else is using that port (often a leftover FanFrame instance). Change the Port setting to `8766` or whatever's free, and update both browser source URLs.

**Art rotates but artist name is blank**
Your filenames don't have ` - ` (space-dash-space). Rename them.

**Art rotates but name shows something weird**
FanFrame takes everything *before* the first ` - ` as the artist. If you named a file `My art - by Nova.png`, the artist becomes "My art". Flip it: `Nova - my art.png`.

**Image looks blurry**
Your browser source dimensions are too small and OBS is scaling it up. Increase Width/Height on the source to match (or exceed) the display size on your canvas.

**Style changes aren't showing up**
Right-click the name browser source → Refresh. Styles are baked in at page load.

**Everything stalls or goes blank mid-stream**
Tools → Scripts → select FanFrame → click the reload button (circular arrow). Then right-click both browser sources → Refresh.

**My font isn't in the dropdown**
Set Font to "Custom…" and type the exact family name in the custom field. It has to be installed on your machine — browser sources can't download fonts.

---

## License

MIT. Do whatever you want with it — use it, fork it, change it, sell hotdogs with it — just keep the copyright line in the file.

See [LICENSE](LICENSE) for the full text.

---

Built by [Red](https://www.twitch.tv/redsky7). No dependencies, no telemetry, runs locally. If you use it on stream, a shout-out is cool but not required.

---

## Special thanks

FanFrame was originally built for [ezzie_thebat_vt](https://www.twitch.tv/ezzie_thebat_vt) — who then convinced me to open-source it so other streamers could use it too. Go watch their streams.

---

## A note on AI

FanFrame is AI-assisted development — the code was written with the help of AI tooling, directed and reviewed by a human (Red). The script logic, design decisions, and all testing are mine.

This README, including the installation instructions and usage guide, was also AI-generated and human-verified. If something reads weird or is wrong, that's on me for not catching it — open an issue.
