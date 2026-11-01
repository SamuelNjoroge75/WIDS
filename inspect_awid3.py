"""Run this FIRST on an AWID3 CSV file. It shows whether the columns and labels
that train_awid3.py needs are there.

  python3 inspect_awid3.py Deauth.csv
"""
import sys

import pandas as pd

if len(sys.argv) < 2:
    sys.exit("Usage: python3 inspect_awid3.py <file.csv>")

path = sys.argv[1]
header = pd.read_csv(path, nrows=0).columns
print(f"{path}: {len(header)} columns\n")

# The columns we need (part of the name is enough)
needed = ["time_epoch", "wlan.sa", "wlan.ta", "wlan.da", "wlan.ra",
          "wlan.fc.type", "wlan.fc.subtype", "antsignal", "label"]
for key in needed:
    found = [c for c in header if key.lower() in c.lower()]
    print(f"  {key:16s} -> {found if found else 'NOT FOUND'}")

label_cols = [c for c in header if c.lower() == "label"]
if label_cols:
    labels = pd.read_csv(path, usecols=label_cols, dtype=str)[label_cols[0]]
    print("\nLabel values in this file:")
    print(labels.value_counts().to_string())
else:
    print("\nNo column called 'Label' found. Look at the column names above.")
