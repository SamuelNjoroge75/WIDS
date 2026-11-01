"""The WIDS/WIPS. Reads Wi-Fi frames, asks the trained model "normal or attack?"
for every device every second, raises an alert, and blocks the attacker (WIPS).

  python3 wids_ml.py --csv Deauth.csv --max-rows 200000      (AWID3 CSV replay)
  python3 wids_ml.py --pcap capture.pcap --trusted-mac aa:bb:cc:dd:ee:ff
  sudo python3 wids_ml.py --iface wlan0mon --trusted-mac aa:bb:cc:dd:ee:ff

--trusted-mac  optional: your access point's address. Access points are also found
               automatically (they send beacons). Attackers often fake an AP's
               address, so the system raises an alert but never blocks it.
--model        which model file to use (default model.pkl)
--block-confidence  block only if the model is at least this sure (default 0.8)
--enforce      really deny the MAC on your own hostapd access point"""
import argparse
import subprocess
import time
from collections import deque
from datetime import datetime

import joblib

from features import FEATURES, extract_features

blocked, warned, last_alert = set(), set(), {}


def log(line):
    print(line)
    with open("alerts.log", "a") as f:
        f.write(line + "\n")


def block(mac, trusted, enforce):
    """WIPS action: record the MAC, and optionally deny it on our own AP."""
    if mac in trusted:
        if mac not in warned:
            warned.add(mac)
            log(f"    [WIPS] {mac} is our own AP (address probably spoofed): NOT blocking")
        return
    if mac in blocked:
        return
    blocked.add(mac)
    with open("blocked_macs.txt", "a") as f:
        f.write(mac + "\n")
    log(f"    [WIPS] BLOCKED {mac} (saved to blocked_macs.txt)")
    if enforce:
        subprocess.run(["hostapd_cli", "deny_acl", "ADD_MAC", mac], check=False)


def check(packets, model, trusted, enforce, cooldown, block_conf):
    check_table(extract_features(packets), model, trusted, enforce, cooldown, block_conf)


def check_table(table, model, trusted, enforce, cooldown, block_conf):
    if table.empty:
        return
    table = table.sort_values("win_start")
    # Access points send beacon frames. Never block those: attackers fake their address.
    trusted.update(table.loc[table.beacon_count > 0, "src"])
    table["prob"] = model.predict_proba(table[FEATURES])[:, 1]   # how sure the model is
    for _, row in table[table.prob >= 0.5].iterrows():
        if row.src in blocked:
            continue
        # one alert per device per `cooldown` seconds, so an attack is not 60 lines
        if row.win_start - last_alert.get(row.src, -1e12) < cooldown:
            continue
        last_alert[row.src] = row.win_start
        when = datetime.fromtimestamp(row.win_start).strftime("%H:%M:%S") if row.win_start > 1e9 \
            else f"t+{int(row.window)}s"
        log(f"[{when}] ALERT: deauth flood from {row.src} "
            f"({int(row.deauth_count)} deauth frames, {int(row.total_frames)} frames in 1s, "
            f"confidence {row.prob:.0%})"
            + (f"  [dataset says: {'ATTACK' if row.label == 1 else 'normal'}]" if "label" in row else ""))
        if row.prob >= block_conf:      # block only when the model is very sure
            block(row.src, trusted, enforce)
        else:
            log(f"    [WIPS] confidence below {block_conf:.0%}: alert only, not blocking")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pcap", help="replay a capture file")
    p.add_argument("--csv", nargs="+", help="replay one or more AWID3 CSV files (no pcap needed)")
    p.add_argument("--max-rows", type=int, default=None, help="with --csv: read only this many rows")
    p.add_argument("--iface", help="monitor-mode interface, e.g. wlan0mon")
    p.add_argument("--model", default="model.pkl")
    p.add_argument("--trusted-mac", action="append", default=[], help="your AP's MAC (repeatable)")
    p.add_argument("--cooldown", type=float, default=10, help="seconds between repeat alerts per device")
    p.add_argument("--block-confidence", type=float, default=0.8, help="block only above this confidence")
    p.add_argument("--enforce", action="store_true", help="really block via hostapd_cli")
    args = p.parse_args()

    model = joblib.load(args.model)
    trusted = {m.lower() for m in args.trusted_mac}
    open("blocked_macs.txt", "w").close()

    if args.csv:
        import data_loaders
        import pandas as pd
        table = pd.concat([data_loaders.load_awid3(f, i, args.max_rows) for i, f in enumerate(args.csv)],
                          ignore_index=True)
        check_table(table, model, trusted, args.enforce, args.cooldown, args.block_confidence)
    elif args.pcap:
        from scapy.all import PcapReader      # only needed for pcap files
        with PcapReader(args.pcap) as reader:
            check(reader, model, trusted, args.enforce, args.cooldown, args.block_confidence)
    elif args.iface:
        print(f"Monitoring {args.iface} (Ctrl+C to stop)")
        buf = deque()
        from scapy.all import AsyncSniffer    # only needed for live capture
        sniffer = AsyncSniffer(iface=args.iface, prn=buf.append, store=False)
        sniffer.start()                      # captures continuously, no gaps
        try:
            while True:
                time.sleep(1)
                pkts = []
                while buf:
                    pkts.append(buf.popleft())
                check(pkts, model, trusted, args.enforce, args.cooldown, args.block_confidence)
        except KeyboardInterrupt:
            sniffer.stop()
    else:
        p.error("give --csv, --pcap or --iface")

    print(f"\nDone. Blocked {len(blocked)} MAC(s): {sorted(blocked)}")


if __name__ == "__main__":
    main()
