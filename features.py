"""Turns Wi-Fi frames into simple numbers the model can learn from.

For every device (source MAC) in every 1-second window we measure what it sent.
The same 8 numbers are used for training (AWID3 CSV or your own capture) and
for the live detector, so the model always sees the same kind of input."""
import pandas as pd

FEATURES = [
    "total_frames",    # frames per second sent by this device
    "deauth_count",    # deauthentication / disassociation frames
    "deauth_ratio",    # share of this device's frames that are deauth
    "beacon_count",
    "data_count",
    "unique_targets",  # how many different devices it sent to
    "avg_signal",      # average signal strength (dBm)
    "signal_std",      # how much the signal strength varies
]


def aggregate(df, window_size=1.0):
    """df needs columns: time, src, dst, type, subtype, signal
    (optional: is_attack = 0/1 for labelled data).
    Returns one row per (window, source MAC)."""
    df = df.copy()
    t0 = df["time"].min()
    df["window"] = ((df["time"] - t0) // window_size).astype(int)
    df["is_deauth"] = ((df["type"] == 0) & (df["subtype"].isin([10, 12]))).astype(int)
    df["is_beacon"] = ((df["type"] == 0) & (df["subtype"] == 8)).astype(int)
    df["is_data"] = (df["type"] == 2).astype(int)

    spec = dict(
        total_frames=("time", "count"),
        deauth_count=("is_deauth", "sum"),
        beacon_count=("is_beacon", "sum"),
        data_count=("is_data", "sum"),
        unique_targets=("dst", "nunique"),
        avg_signal=("signal", "mean"),
        signal_std=("signal", "std"),
    )
    if "is_attack" in df.columns:
        spec["label"] = ("is_attack", "max")   # 1 if any attack frame in the window

    out = df.groupby(["window", "src"]).agg(**spec).reset_index()
    out["deauth_ratio"] = out["deauth_count"] / out["total_frames"]
    out["signal_std"] = out["signal_std"].fillna(0)
    out["win_start"] = t0 + out["window"] * window_size
    return out


def extract_features(packets, window_size=1.0):
    """Read Scapy packets (pcap file or live capture) and return the table."""
    from scapy.all import Dot11, RadioTap

    rows = []
    for pkt in packets:
        if not pkt.haslayer(Dot11):
            continue
        d = pkt[Dot11]
        if d.addr2 is None:
            continue
        signal = pkt[RadioTap].dBm_AntSignal if pkt.haslayer(RadioTap) else None
        rows.append({
            "time": float(pkt.time),
            "src": d.addr2.lower(),
            "dst": (d.addr1 or "").lower(),
            "type": d.type,
            "subtype": d.subtype,
            "signal": signal if signal is not None else -70,
        })
    if not rows:
        return pd.DataFrame(columns=["window", "src", "win_start"] + FEATURES)
    return aggregate(pd.DataFrame(rows), window_size)
