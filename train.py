"""Train and honestly evaluate the deauth-flood detector on AWID3.

  python train.py --from-file train_args.txt      (the list scan_labels.py made)
  python train.py --awid3 file1.csv file2.csv     (or name the files yourself)

Stress test (train WITHOUT the deauth-counting features, separate output files):
  python train.py --from-file train_args.txt --drop deauth_count deauth_ratio

Outputs: model.pkl, confusion_matrix.png, results.json"""
import argparse
import json
import sys

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score,
                             confusion_matrix, f1_score, precision_score,
                             recall_score)
from sklearn.model_selection import (GroupShuffleSplit, StratifiedGroupKFold,
                                     cross_validate)

import data_loaders as dl
from features import FEATURES

RULE_THRESHOLD = 10   # the simple rule: "10 or more deauth frames in 1 second = attack"

# ------------------------------------------------------------------ inputs
# --from-file FILE: read the options from a text file (one per line), e.g. the
# train_args.txt that scan_labels.py writes. (The @file trick fails in PowerShell.)
if "--from-file" in sys.argv:
    i = sys.argv.index("--from-file")
    try:
        lines = [ln.strip() for ln in open(sys.argv[i + 1]) if ln.strip()]
    except (IndexError, FileNotFoundError):
        sys.exit("--from-file needs an existing file, e.g. --from-file train_args.txt "
                 "(run scan_labels.py first to create it)")
    sys.argv[i:i + 2] = lines

p = argparse.ArgumentParser()
p.add_argument("--from-file", metavar="FILE", help="read the options from a text file, e.g. train_args.txt")
p.add_argument("--awid3", nargs="+", metavar="CSV", required=True, help="AWID3 CSV file(s)")
p.add_argument("--max-rows", type=int, default=None, help="read only this many rows per file")
p.add_argument("--drop", nargs="+", metavar="FEATURE", default=[],
               help="stress test: train WITHOUT these features (e.g. --drop deauth_count deauth_ratio). "
                    "Saves separate *_ablation files and leaves your main results untouched")
p.add_argument("--max-windows", type=int, default=20000, help="keep at most this many rows per class")
args = p.parse_args()

DROPPED = args.drop
bad = [f for f in DROPPED if f not in FEATURES]
if bad:
    sys.exit(f"Unknown feature(s) {bad}. Choose from: {FEATURES}")
USE = [f for f in FEATURES if f not in DROPPED]
if DROPPED:
    print(f"\nSTRESS TEST: training WITHOUT {DROPPED}. Using only {USE}")

data = pd.concat([dl.load_awid3(f, i, args.max_rows) for i, f in enumerate(args.awid3)], ignore_index=True)

# keep a small subset of each class (the brief asks for a small subset)
kept = []
for lab in (0, 1):
    cls = data[data.label == lab]
    kept.append(cls.sample(min(len(cls), args.max_windows), random_state=1))
data = pd.concat(kept, ignore_index=True)

n_attack, n_normal = int((data.label == 1).sum()), int((data.label == 0).sum())
print(f"\nRows used: {len(data)}  (normal: {n_normal}, attack: {n_attack})")
if n_attack < 10 or n_normal < 10:
    sys.exit("Not enough rows of both classes to train. Check your files and labels.")

X, y, groups = data[USE], data["label"], data["group"]

# ------------------------------------------------------------------ split
# Fair split: whole 30-second blocks go to train OR test, never both, so the
# model cannot "cheat" by seeing the second right next to a test second.
for seed in range(50):
    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=seed).split(X, y, groups))
    if y.iloc[te].sum() >= 5 and y.iloc[tr].sum() >= 5:
        break
else:
    sys.exit("Could not make a split with attacks on both sides. You need more attack data.")
X_train, X_test, y_train, y_test = X.iloc[tr], X.iloc[te], y.iloc[tr], y.iloc[te]

model = RandomForestClassifier(n_estimators=100, class_weight="balanced", random_state=1)
model.fit(X_train, y_train)
pred = model.predict(X_test)


def scores(truth, guess):
    return {
        "accuracy": accuracy_score(truth, guess),
        "precision": precision_score(truth, guess, zero_division=0),
        "recall": recall_score(truth, guess, zero_division=0),
        "f1": f1_score(truth, guess, zero_division=0),
    }


rule_guess = (data.loc[X_test.index, "deauth_count"] >= RULE_THRESHOLD).astype(int)
results = {
    "Always say 'normal'": scores(y_test, np.zeros(len(y_test), dtype=int)),
    f"Simple rule (deauth >= {RULE_THRESHOLD}/s)": scores(y_test, rule_guess),
    "Random Forest": scores(y_test, pred),
}

print(f"\nTest set: {len(y_test)} rows ({int(y_test.sum())} attacks) the model never saw\n")
print(f"{'':30s}{'accuracy':>10s}{'precision':>11s}{'recall':>9s}{'F1':>7s}")
for name, s in results.items():
    print(f"{name:30s}{s['accuracy'] * 100:9.2f}%{s['precision']:11.2f}{s['recall']:9.2f}{s['f1']:7.2f}")

cm = confusion_matrix(y_test, pred, labels=[0, 1])
print("\nRandom Forest confusion matrix (rows = real, columns = predicted):")
print(cm)
print(f"  caught {cm[1, 1]} of {cm[1].sum()} attacks, {cm[0, 1]} false alarms, {cm[1, 0]} missed")

# repeat with 5 different splits for a steadier number
try:
    cv = cross_validate(
        RandomForestClassifier(n_estimators=100, class_weight="balanced", random_state=1), X, y,
        groups=groups, cv=StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=1),
        scoring=["accuracy", "f1"])
    cv_acc, cv_f1 = cv["test_accuracy"], cv["test_f1"]
    print(f"\n5-fold block cross-validation: accuracy {cv_acc.mean() * 100:.2f}% (+/- {cv_acc.std() * 100:.2f}), "
          f"attack F1 {cv_f1.mean():.2f} (+/- {cv_f1.std():.2f})")
except ValueError as e:
    cv_acc = cv_f1 = np.array([np.nan])
    print(f"\nCross-validation skipped: {e}")

importance = dict(sorted(zip(USE, model.feature_importances_.round(3).tolist()), key=lambda x: -x[1]))
print("\nFeature importance:")
for k, v in importance.items():
    print(f"  {k:15s} {v:.2f}")

# ------------------------------------------------------------------ save
tag = "_ablation" if DROPPED else ""
model_file = f"model{tag}.pkl"
joblib.dump(model, model_file)
ConfusionMatrixDisplay.from_predictions(y_test, pred, display_labels=["normal", "attack"], cmap="Blues")
plt.title("Deauth flood detection - confusion matrix" + (" (STRESS TEST)" if DROPPED else ""))
plt.savefig(f"confusion_matrix{tag}.png", dpi=150, bbox_inches="tight")
json.dump({
    "dropped_features": DROPPED, "source": "AWID3: " + ", ".join(args.awid3),
    "rows": len(data), "normal": n_normal, "attack": n_attack,
    "test_rows": int(len(y_test)), "test_attacks": int(y_test.sum()),
    "results": results, "confusion_matrix": cm.tolist(),
    "cv_accuracy": float(np.nanmean(cv_acc)), "cv_f1": float(np.nanmean(cv_f1)),
    "feature_importance": importance,
}, open(f"results{tag}.json", "w"), indent=2)

print(f"\nSaved {model_file}, confusion_matrix{tag}.png, results{tag}.json")
if DROPPED:
    print("This was a stress test. Your main model.pkl and results.json were NOT changed.")
