"""Registry of known warm-up / cool-down runs.

This replaces the copy-pasted ``plot_temperature_series(...)`` blocks from the
original notebook.  Each entry captures the invariant parameters of a run; the
notebook then loops over these (and over ``quantity in ('power', 'voltage')``)
instead of duplicating call blocks.

``start_time`` / ``end_time`` are stored as UTC ISO strings ('Z') to reproduce
the original analyses exactly.  Omit ``start_time`` to fall back to the notes'
Date field (Pacific -> UTC), which lands ~1 min earlier (session-creation time
vs. first-sweep time).
"""

from __future__ import annotations

from .series import build_temperature_series

DATASETS = {
    "warmup_0429": {
        "date": "2026.04.29",
        "time": "22.56.46",
        "chunk_size": 7,
        "start_time": "2026-04-30T06:49:22.000Z",
        # No end_time: nominal per-sweep duration is used.
        "sweep_duration_s": 110.0,
        "temp_file": "20260506-085949-graph.csv",
        "distance": "~12 cm",
        "label": "Warm-up 04/29 (≈60 K → room)",
    },
    "cooldown_0521": {
        "date": "2026.05.21",
        "time": "11.25.20",
        "chunk_size": 2,
        "start_time": "2026-05-21T18:25:54.000Z",
        "end_time": "2026-05-22T22:21:25.000Z",
        "temp_file": "20260524-031847-graph.csv",
        "distance": "~12 cm",
        "label": "Cool-down 05/21 (room → 4 K)",
    },
    "warmup_0522": {
        "date": "2026.05.22",
        "time": "15.49.08",
        "chunk_size": 2,
        "start_time": "2026-05-22T22:50:06.000Z",
        "end_time": "2026-05-25T07:31:52.000Z",
        "temp_file": "20260601-022922-graph.csv",
        "distance": "~12 cm",
        "label": "Warm-up 05/22 (4 K → room)",
    },
}


def build(name, *, chunk_size=None, verbose=True, **overrides):
    """Build a temperature series for a registered run.

    Registry values supply the defaults; ``chunk_size`` and any keyword in
    ``overrides`` win.  Keys not understood by
    :func:`~thz_analysis.series.build_temperature_series` (``label``) are dropped.
    """
    if name not in DATASETS:
        raise KeyError(f"Unknown dataset {name!r}. Known: {list(DATASETS)}")
    cfg = {k: v for k, v in DATASETS[name].items() if k != "label"}
    date = cfg.pop("date")
    time = cfg.pop("time")
    cs = chunk_size if chunk_size is not None else cfg.pop("chunk_size")
    cfg.pop("chunk_size", None)  # drop registry default if an override was given
    cfg.update(overrides)
    return build_temperature_series(date, time, cs, verbose=verbose, **cfg)
