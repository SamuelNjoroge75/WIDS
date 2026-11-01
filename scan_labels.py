"""AWID3 splits each capture into many small CSV files. Not every file contains
attack frames. This reads ONLY the label column of each file (fast) and tells
you which files to train on.

  python scan_labels.py Deauth_*.csv        (Mac/Linux)
  python scan_labels.py .                   (every .csv in this folder, works everywhere)
"""
import glob
import os
import re
import sys

import pandas as pd

if len(sys.argv) < 2:
    sys.exit("Usage: python scan_labels.py <folder or files>")

paths = []
for arg in sys.argv[1:]:
    if os.path.isdir(arg):
        paths += glob.glob(os.path.join(arg, "*.csv"))
    else:
        paths += glob.glob(arg) or [arg]
paths = sorted(set(paths), key=lambda s: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)])
if not paths:
    sys.exit("No CSV files found.")

print(f"{'file':28s}{'rows':>9s}{'normal':>9s}{'deauth':>9s}{'other':>8s}")
with_attack, normal_only = [], []
for path in paths:
    header = pd.read_csv(path, nrows=0).columns
    label_col = next((c for c in header if c.lower() == "label"), None)
    if label_col is None:
        guesses = [c for c in header if "label" in c.lower() or "class" in c.lower()]
        print(f"{os.path.basename(path):28s} NO 'Label' column. Possible: {guesses or 'none found'}")
        continue
    lab = pd.read_csv(path, usecols=[label_col], dtype=str)[label_col].fillna("").str.lower()
    normal = int(lab.str.contains("normal").sum())
    deauth = int(lab.str.contains("deauth").sum())
    other = len(lab) - normal - deauth
    print(f"{os.path.basename(path):28s}{len(lab):9d}{normal:9d}{deauth:9d}{other:8d}")
    (with_attack if deauth > 0 else normal_only).append(path)

print(f"\nFiles with deauth attack rows: {len(with_attack)}")
if with_attack:
    # normal-only files closest (in file order) to the attack files match the conditions best
    pos = {p: i for i, p in enumerate(paths)}
    near = sorted(normal_only, key=lambda p: min(abs(pos[p] - pos[a]) for a in with_attack))[:3]
    chosen = near + with_attack
    chosen.sort(key=lambda p: pos[p])
    with open("train_args.txt", "w") as f:       # one argument per line, no quoting problems
        f.write("--awid3\n" + "\n".join(chosen) + "\n")
    print(f"Training files chosen: {len(with_attack)} with attacks + {len(near)} normal-only "
          f"({', '.join(os.path.basename(p) for p in near)})")
    print("Saved the list to train_args.txt. Now run:\n")
    print("python train.py --from-file train_args.txt")
    print("\n(On Windows type py instead of python if python is not found.)")
else:
    print("None of these files contain deauth rows. Download other chunks, "
          "or check the label spelling with inspect_awid3.py.")
