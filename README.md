# THz temperature / time analysis

Analysis toolkit for THz spectrometer transmission scans taken while a sample
warms up or cools down inside a dilution refrigerator. It aligns each averaged
sweep to a fridge temperature (by timestamp) and produces temperature-colored
spectra, animations, and band statistics for **both** the Power and Voltage
channels.

## Layout

```
thz_analysis/          importable package (analysis + plotting library)
  config.py            data-root + timezone resolution
  io.py                loaders + Scan Notes parser
  series.py            chunk-averaging, temperature assignment, band stats
  plotting.py          static plots, animations, single-scan plots
  datasets.py          registry of known warm-up / cool-down runs
notebooks/
  temperature_time_analysis.ipynb   thin driver: imports thz_analysis, runs analyses
<DATE>/                raw scan folders (e.g. 2026.05.22/)
RufusTempData/         dilution-fridge temperature logs
temp_plots.ipynb       original notebook, kept for reference
```

## Install

One-time, in whatever Python environment you use (installs deps + makes
`import thz_analysis` work from any folder):

```bash
pip install -e .
```

(Or `pip install -r requirements.txt` if you'd rather rely on the notebook's
`sys.path` shim instead of installing the package.)

---

# Workflows

## A. Locally in VS Code

1. Clone the group repo and open the folder in VS Code.
2. Create/select a Python environment and install once:
   ```bash
   python -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -e .
   ```
   In VS Code pick this interpreter (Command Palette → *Python: Select Interpreter*).
3. Work either way:
   - **Notebook:** open `notebooks/temperature_time_analysis.ipynb` and run the cells.
   - **Script / interactive:** anywhere in the repo,
     ```python
     import thz_analysis as thz
     result = thz.datasets.build("warmup_0522")
     thz.plot_temperature_series(result, quantity="power")
     thz.plot_temperature_series(result, quantity="voltage")
     ```
   No path setup is needed locally — the package auto-detects the repo folder that
   holds the `<DATE>` scan directories.

## B. Online in Google Colab

Put this at the top of a Colab notebook:

```python
# 1. Get the code (from your group's git)
!git clone https://github.com/<your-group>/<this-repo>.git
%cd <this-repo>
!pip install -e .

import thz_analysis as thz
```

Then choose where the **data** lives:

- **Data is committed in the repo** (small CSVs, uses git-LFS for big media): nothing
  else to do — paths auto-detect from the cloned folder.
- **Data lives on Google Drive** instead: mount Drive and point at it:
  ```python
  from google.colab import drive
  drive.mount('/content/drive')
  thz.set_data_root('/content/drive/MyDrive')   # holds the <DATE> dirs (or a Data/ subdir) + RufusTempData/
  ```
  Colab is auto-detected, so if your Drive uses the historical
  `/content/drive/MyDrive` layout you can even skip `set_data_root`.

After that the analysis calls are identical to local.

## C. When you get new data to analyze

1. **Copy the files into the data root** (the repo folder locally, or your Drive
   root in Colab):
   - the whole scan-session folder `YYYY.MM.DD/` containing its four files
     (`… Scan Data (Raw).csv`, `… (Avg).csv`, `… Scan Data.csv`, `… Scan Notes.txt`);
   - the new fridge log into `RufusTempData/`.
2. **Register the run** by adding one entry to `DATASETS` in
   `thz_analysis/datasets.py`:
   ```python
   "warmup_0730": {
       "date": "2026.07.30",              # the YYYY.MM.DD folder name
       "time": "09.15.00",               # the HH.MM.SS prefix on the files
       "chunk_size": 2,                  # how many raw sweeps to average per trace
       "start_time": "2026-07-30T16:15:00.000Z",   # first-sweep time, UTC ('Z')
       "end_time":   "2026-08-01T03:00:00.000Z",   # last-sweep time, UTC ('Z') — omit to
                                                    # use nominal per-sweep timing instead
       "temp_file": "20260801-xxxxxx-graph.csv",   # the fridge log filename
       "distance": "~12 cm",             # title metadata only
       "label": "Warm-up 07/30 (4 K → room)",
   },
   ```
   Then:
   ```python
   result = thz.datasets.build("warmup_0730")
   ```
   Or skip the registry and call `thz.build_temperature_series("2026.07.30", "09.15.00",
   chunk_size=2, temp_file="…-graph.csv", start_time=..., end_time=..., distance="~12 cm")`.

**Picking the parameters:**
- `start_time` / `end_time` are given as **UTC** ISO strings ending in `Z` (used verbatim).
  If you'd rather type the acquisition PC's clock time, pass a plain string with no `Z`
  (e.g. `"2026-07-30 09:15:00"`) — it's interpreted as Pacific and converted for you.
  `end_time` is only needed for the interpolated-timing mode; leave it out to fall back
  to `sweep_duration_s` (nominal seconds per sweep, default 110).
- `chunk_size` = raw sweeps averaged per temperature trace. Smaller = finer temperature
  resolution but noisier; larger = smoother but coarser. (Raw files hold ~2× the "Number
  of Scans" from the notes, since each scan is an up+down sweep.)
- `temp_file` matches a filename in `RufusTempData/`. Confirm it time-overlaps the scan
  window, e.g.:
  ```python
  print(thz.load_fridge_temps("…-graph.csv")["time"].agg(["min", "max"]))
  ```
- `value_id` defaults to `"4K_TEMPERATURE"`; pass another id if a log has more sensors.

## D. Updating the repo (everyday git)

The code lives on GitHub; the data does **not** (it's ignored by `.gitignore` and
kept on shared Drive). To get someone else's latest code, or to publish your own
changes:

**Get the latest code** (do this before you start working):
```bash
git pull
```

**Save and publish your changes** (e.g. after adding a run to `datasets.py` or
tweaking a plot):
```bash
git add -A                       # stage everything that changed (data stays ignored)
git commit -m "describe what changed"   # e.g. "add warmup_0730 dataset"
git push                         # upload to GitHub
```

**See what you've changed before committing:**
```bash
git status        # which files changed / are staged
git diff          # the exact line-by-line changes
```

Notes:
- Your `<DATE>/` scan folders and `RufusTempData/` are always ignored, so `git add -A`
  never uploads data by accident.
- If two people edit the same file, `git pull` may report a *merge conflict*; git marks
  the clashing lines in the file with `<<<<<<<` / `>>>>>>>` markers — edit to keep what
  you want, remove the markers, then `git add` + `git commit`.
- Good practice: `git pull` before you start, `git push` when you finish, and write a
  short, clear commit message describing *what* changed and *why*.

---

## Where the data lives (path resolution)

`thz_analysis` finds the data root using this precedence (first hit wins):

1. `thz.set_data_root("/path/to/data")`
2. the `THZ_DATA_ROOT` environment variable
3. Google Colab -> `/content/drive/MyDrive`
4. auto-detected repo folder containing the `<DATE>` scan directories

Scan folders are used directly at the root, or under `Data/` if that subfolder
exists (the historical Colab layout). Fridge logs are read from
`<root>/RufusTempData/`.

## Timezones (important)

Scan timestamps are written in the **acquisition PC's local Pacific time**
(PDT in summer, PST in winter). Fridge logs are always **UTC**. The package
parses scan notes with the named zone `America/Los_Angeles`, so the PDT/PST
switch is handled automatically — you never hand-compute a `...Z` value.

- Auto: `build_temperature_series(...)` uses the notes `Date:` field as the start.
- Override with a naive/local string (interpreted as Pacific):
  `start_time="2026-05-22 15:50:06"`.
- Override with an explicit UTC string (used verbatim):
  `start_time="2026-05-22T22:50:06.000Z"`.

Change the assumed local zone with `thz.set_timezone("America/Denver")`.

## Quick start

```python
import thz_analysis as thz

# Use the registry (no repeated parameter blocks):
result = thz.datasets.build("warmup_0522", chunk_size=2)

thz.plot_temperature_series(result, quantity="power")     # log-y
thz.plot_temperature_series(result, quantity="voltage")   # signed, linear-y

thz.animate_temperature_series(result, quantity="voltage",
                               save_path="warmup_voltage.gif", fps=8, trail_length=5)

thz.plot_band_stat_vs_temperature(result, freq_band=(1000, 1200),
                                  statistic="mean", quantity="voltage")
```

Or drive it directly without the registry:

```python
result = thz.build_temperature_series(
    "2026.05.22", "15.49.08", chunk_size=2,
    temp_file="20260601-022922-graph.csv",
    start_time="2026-05-22T22:50:06.000Z",
    end_time="2026-05-25T07:31:52.000Z",
    distance="~12 cm",
)
```
