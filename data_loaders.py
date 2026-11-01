"""Reads AWID3 CSV files and gives every row its label.

Returns one row per (device, second) with the 8 features, a label
(0 = normal, 1 = deauth attack) and a group number (30-second block)
used to split train and test fairly."""
import sys

import pandas as pd

from features import aggregate

BLOCK = 30  # seconds per block; a block is never split between train and test



def _finish(table, file_id):
    table["file_id"] = file_id
    table["group"] = file_id * 1_000_000 + table["window"] // BLOCK
    return table


# ---------------------------------------------------------------- AWID3 CSV
# Column names in AWID3-CSV (run inspect_awid3.py to check them on your files).
COLS = {
    "time": ["frame.time_epoch"],
    "src": ["wlan.sa", "wlan.ta"],
    "dst": ["wlan.da", "wlan.ra"],
    "type": ["wlan.fc.type"],
    "subtype": ["wlan.fc.subtype"],
    "signal": ["radiotap.dbm_antsignal"],
    "label": ["Label", "label"],
}
ATTACK_WORD = "deauth"   # label text that means "deauth attack"
NORMAL_WORD = "normal"   # label text that means "normal"


def _to_num(series):
    """Text to numbers. Handles blanks, '?' and hex such as 0x000c."""
    s = series.astype(str).str.strip()
    out = pd.to_numeric(s, errors="coerce")
    for i in s[out.isna() & s.str.lower().str.startswith("0x")].index:
        try:
            out[i] = int(s[i], 16)
        except ValueError:
            pass
    return out


def _first_number(series):
    """Signal strength can be text with one value per antenna, e.g. '-45-47'.
    Take the first number. Blanks and '?' become NaN."""
    return pd.to_numeric(series.astype(str).str.extract(r"(-?\d+(?:\.\d+)?)")[0], errors="coerce")


def _first_valid(raw, names):
    result = None
    for n in names:
        if n in raw.columns:
            col = raw[n].replace({"": None, "?": None})
            result = col if result is None else result.fillna(col)
    return result


def load_awid3(path, file_id, max_rows=None):
    header = pd.read_csv(path, nrows=0).columns
    wanted = [c for names in COLS.values() for c in names if c in header]
    missing = [k for k, names in COLS.items() if not any(n in header for n in names)]
    if missing:
        sys.exit(f"{path}: cannot find columns for {missing}. "
                 f"Run inspect_awid3.py, then edit COLS in data_loaders.py.")
    raw = pd.read_csv(path, usecols=wanted, nrows=max_rows, dtype=str, low_memory=False)
    df = pd.DataFrame({
        "time": _to_num(_first_valid(raw, COLS["time"])),
        "src": _first_valid(raw, COLS["src"]).str.lower(),
        "dst": _first_valid(raw, COLS["dst"]).fillna("").str.lower(),
        "type": _to_num(_first_valid(raw, COLS["type"])),
        "subtype": _to_num(_first_valid(raw, COLS["subtype"])),
        "signal": _first_number(_first_valid(raw, COLS["signal"])).fillna(-70),
    })
    label = _first_valid(raw, COLS["label"]).fillna("").str.lower()
    df["is_attack"] = label.str.contains(ATTACK_WORD).astype(int)
    keep = label.str.contains(ATTACK_WORD) | label.str.contains(NORMAL_WORD)
    no_sender = int((keep & (df["time"].isna() | df["src"].isna())).sum())
    other_label = int((~keep).sum())
    df = df[keep & df["time"].notna() & df["src"].notna()]
    print(f"{path}: kept {len(df)} of {len(raw)} frames, {int(df.is_attack.sum())} are deauth attack frames "
          f"(skipped: {no_sender} with no sender address such as ACK frames, {other_label} with another label)")
    return _finish(aggregate(df), file_id)
