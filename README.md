<<<<<<< HEAD
# Wi-Fi Deauthentication Flood Detector (WIDS/WIPS)

A small system that uses machine learning to spot **deauthentication flood attacks** on a Wi-Fi network,
raise an alert, and block the attacker.

## 1. What it does

A **deauthentication frame** is a Wi-Fi message that says "disconnect this device." Normally the router sends
it. But nothing stops an attacker from forging it, so an attacker can send thousands of them and keep users
offline. That is a **deauthentication flood**.

This system:

- **Detects the attack (WIDS).** Every second, it looks at what each device sent and asks a Random Forest
  model: *normal or attack?*
- **Prevents it (WIPS).** When the model is very sure, it blocks the attacker's MAC address (it saves the
  address to `blocked_macs.txt`). It never blocks an access point.
- **Learns from real data.** It is trained and tested on a small subset of **AWID3**, a public Wi-Fi attack
  dataset. No Wi-Fi hardware is needed.

## 2. How it works

```
Wi-Fi traffic (AWID3 files)
        |
  1. COUNT      for each device, each second: count what it sent (8 numbers)
        |
  2. TRAIN      a Random Forest learns what normal and attack look like
        |
  3. TEST       it is scored on traffic it has never seen
        |
  4. DETECT     for new traffic, it labels every device-second: normal or attack
        |
  5. RESPOND    attack  ->  raise an alert  ->  block the attacker's MAC
```

**The 8 numbers** the model looks at, for one device in one second:

| Number | What it means |
|---|---|
| `total_frames` | How many frames the device sent |
| `deauth_count` | How many of them were "disconnect" frames |
| `deauth_ratio` | The share of its frames that were "disconnect" frames |
| `beacon_count` | How many "I'm here" announcements it sent (only access points send these) |
| `data_count` | How many ordinary data frames it sent |
| `unique_targets` | How many different devices it sent to |
| `avg_signal` | Its average signal strength |
| `signal_std` | How much its signal strength jumps around |

**The model** is a **Random Forest**: 100 small decision trees that each vote "normal" or "attack." The
majority wins.

**The test is fair.** The data is split in 30-second blocks, and a block is used for either training or
testing, never both. Neighbouring seconds of an attack look almost the same, so mixing them would let the
model peek at the answers.

**How it responds to an attack:**

| The model is... | What the system does |
|---|---|
| At least 50% sure it is an attack | Raises an alert (at most once per device every 10 seconds) |
| At least 80% sure, and the device is not an access point | Also blocks the device's MAC address |
| Looking at an access point | Alerts, but never blocks. Attackers often fake an access point's address |

## 3. Results

These come from my final run on 15 AWID3 chunk files: 3,876 device-seconds (3,473 normal, 403 attack). The
test set had 899 device-seconds that the model never saw, including 92 attacks.

| Method | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|
| Always say "normal" | 89.8% | 0.00 | 0.00 | 0.00 |
| Simple rule (10 or more deauth frames per second) | 99.2% | 1.00 | 0.92 | 0.96 |
| **Random Forest** | **99.9%** | 1.00 | 0.99 | **0.99** |
| Random Forest without the deauth counts | 99.2% | 0.97 | 0.96 | 0.96 |

- **Confusion matrix (Random Forest):** 807 normal correct, 0 false alarms, 1 attack missed, **91 of 92
  attacks caught.**
- **Cross-validation (5 rounds):** 99.9% accuracy, F1 0.996.
- **Why the score is so high:** deauth floods are blatant, so even the simple rule scores 99.2%. The Random
  Forest's gain is catching the harder, slower attacks (recall 0.92 to 0.99).
- **Stress test:** with the two deauth-counting numbers removed, the model still reached F1 0.96. So it is
  not only counting deauth frames. It also uses signal strength and traffic patterns.

**How to read the scores:**

| Score | Question it answers |
|---|---|
| Accuracy | What share of all answers were right? (Misleading alone, since attacks are rare) |
| Precision | Of the alerts raised, how many were real attacks? |
| Recall | Of the real attacks, how many were caught? |
| F1 | One score that is high only when precision and recall are both high |

## 4. Limits

- **Small test.** The test set has 92 attacks from one capture session, so results in the real world may be
  lower.
- **Forged addresses.** In a deauth attack the sender address can be faked, even to look like an innocent
  device. So blocking by MAC address is not fully reliable. The real defence is to turn on 802.11w (Protected
  Management Frames) on the access point. This system is a second line of defence.
- **Replay, not live.** The demo replays recorded AWID3 traffic. `wids_ml.py` can also read capture files or
  sniff live, but those paths are not tested on this data.

## 5. The files

| File | What it does |
|---|---|
| `scan_labels.py` | Finds which data chunks contain attacks and saves the list to train on |
| `inspect_awid3.py` | Checks a data file has the columns and labels the code needs |
| `data_loaders.py` | Reads the AWID3 files and labels every row normal or attack |
| `features.py` | Turns Wi-Fi frames into the 8 numbers |
| `train.py` | Trains and tests the model, compares it with simple methods, runs the stress test |
| `wids_ml.py` | The detector: alerts and blocks |
| `make_poster.py` | Builds the project poster from the results (optional) |
| `requirements.txt` | The libraries to install |
| `.gitignore` | Keeps data and generated files out of GitHub |

The programs also create: `train_args.txt`, `model.pkl`, `results.json`, `confusion_matrix.png`,
`alerts.log` and `blocked_macs.txt`. The stress test creates matching `*_ablation` files.

## 6. How to run it

On Windows type `py` instead of `python`.

**Setup (once).** Install Python 3.10 or newer, open this folder in a terminal, and run:

```
pip install -r requirements.txt
```

**Data.** The data is not included (it belongs to its authors and is large). Get the **Deauth** CSV files of
AWID3 (33 chunks, `Deauth_0.csv` to `Deauth_32.csv`) from the authors at **icsdweb.aegean.gr/awid**, and put
them in a folder called `deauth_chunks` inside this folder. Only the later chunks contain attacks.

**Steps, in order:**

| Step | Command | What it does |
|---|---|---|
| 1 | `python scan_labels.py deauth_chunks` | Shows which chunks contain attacks and saves `train_args.txt` |
| 2 | `python inspect_awid3.py deauth_chunks/Deauth_30.csv` | Checks the columns exist. Use any chunk that step 1 showed with attacks |
| 3 | `python train.py --from-file train_args.txt` | Trains and tests the model, prints the results, saves `model.pkl` |
| 4 | `python train.py --from-file train_args.txt --drop deauth_count deauth_ratio` | Optional stress test. Saves separate `*_ablation` files |
| 5 | `python wids_ml.py --csv deauth_chunks/Deauth_30.csv` | The demo: replays traffic, raises alerts, blocks attackers |

Add `--max-rows 500000` to steps 3 to 5 if your computer is slow or runs out of memory.

**What you should see:**

- **Step 1:** a table of the files, then `Saved the list to train_args.txt`.
- **Step 2:** a column name beside each item, not `NOT FOUND`, and the labels `Normal` and `Deauth`.
- **Step 3:** the comparison table from section 3, a confusion matrix, and
  `Saved model.pkl, confusion_matrix.png, results.json`.
- **Step 5:** lines like `ALERT: deauth flood from <MAC> (... confidence 100%)`, each ending with
  `[dataset says: ATTACK]` or `[dataset says: normal]` (the dataset's own label, shown so you can judge each
  alert). Lines starting `[WIPS]` say `BLOCKED` or `NOT blocking`. It finishes with
  `Done. Blocked N MAC(s)`.

## 7. Data and credit

Data: AWID3. Chatzoglou, Kambourakis and Kolias, "Empirical Evaluation of Attacks Against IEEE 802.11
Enterprise Networks: The AWID3 Dataset," IEEE Access, vol. 9, pp. 34188-34205, 2021.
=======
# WIDS
This is a wireless Intrusion Detection System made with help of Claude AI
>>>>>>> 98dbfe08ecc67a5793c523603327d3fd3b016746
