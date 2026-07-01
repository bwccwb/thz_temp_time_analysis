"""Portable analysis toolkit for THz spectrometer temperature/time studies.

Runs identically from a text editor, a local Jupyter kernel, or Google Colab.
Point it at your data with any one of:

* ``thz_analysis.set_data_root("/path/to/data")``
* the ``THZ_DATA_ROOT`` environment variable
* running in Colab (defaults to ``/content/drive/MyDrive``)
* nothing -- it auto-detects the repo folder holding the ``<DATE>`` scan dirs.

Typical use::

    import thz_analysis as thz
    result = thz.build_temperature_series(
        "2026.05.22", "15.49.08", chunk_size=2,
        temp_file="20260601-022922-graph.csv",
        start_time="2026-05-22T22:50:06.000Z",
        end_time="2026-05-25T07:31:52.000Z",
        distance="~12 cm",
    )
    thz.plot_temperature_series(result, quantity="power")
    thz.plot_temperature_series(result, quantity="voltage")   # new: signed, linear-y
"""

from .config import (
    set_data_root, get_data_root, get_scans_root, get_fridge_root,
    scan_path, fridge_path, set_timezone, get_timezone, to_utc,
)
from .io import (
    load_raw_sweeps, parse_scan_notes, load_fridge_temps,
    load_scan_data, load_scan_data_many,
    get_freq, get_volt, get_pow, get_smooth, get_bkd, smooth_bkd,
    get_norm, get_norm_smooth,
)
from .series import (
    QUANTITIES, chunk_average_scans, assign_temperatures,
    build_temperature_series, series_signal, band_stat_vs_temperature,
    coefficient_of_variation, gauss_smooth, gauss_bkd, gaussian, erf,
)
from .plotting import (
    plot_temperature_series, animate_temperature_series,
    plot_band_stat_vs_temperature, plot_water,
    plot_all, plot_volt, plot_pow, plot_smooth_pow,
)
from . import datasets

__all__ = [
    # config
    "set_data_root", "get_data_root", "get_scans_root", "get_fridge_root",
    "scan_path", "fridge_path", "set_timezone", "get_timezone", "to_utc",
    # io
    "load_raw_sweeps", "parse_scan_notes", "load_fridge_temps",
    "load_scan_data", "load_scan_data_many",
    "get_freq", "get_volt", "get_pow", "get_smooth", "get_bkd", "smooth_bkd",
    "get_norm", "get_norm_smooth",
    # series
    "QUANTITIES", "chunk_average_scans", "assign_temperatures",
    "build_temperature_series", "series_signal", "band_stat_vs_temperature",
    "coefficient_of_variation", "gauss_smooth", "gauss_bkd", "gaussian", "erf",
    # plotting
    "plot_temperature_series", "animate_temperature_series",
    "plot_band_stat_vs_temperature", "plot_water",
    "plot_all", "plot_volt", "plot_pow", "plot_smooth_pow",
    # registry
    "datasets",
]
