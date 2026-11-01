"""Builds your A1 poster (poster.pptx) from the results train.py saved.

  python make_poster.py --name "Your Name" --id 123456
  python make_poster.py --draft          (placeholders, if you have no results yet)

It reads results.json and confusion_matrix.png from this folder, so the numbers
on the poster are always the ones your model really produced.
Open poster.pptx in PowerPoint to adjust wording, then export to PDF to print."""
import argparse
import json
import os

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

p = argparse.ArgumentParser()
p.add_argument("--results", default="results.json")
p.add_argument("--image", default=None, help="confusion matrix picture (default: next to results)")
p.add_argument("--name", default="[Your full name]")
p.add_argument("--id", default="[Student ID]")
p.add_argument("--draft", action="store_true", help="placeholders instead of numbers")
p.add_argument("--repo", default="", help="your GitHub link, shown at the bottom of the poster")
p.add_argument("--out", default="poster.pptx")
args = p.parse_args()


def rgb(h):
    return RGBColor.from_string(h)


NAVY, TEAL, LIGHT, ORANGE, GREEN, GREY, WHITE, PALE, RED = (
    "12263F", "1F7A8C", "F2F6FA", "D9531E", "2E8B57", "44505C", "FFFFFF", "CFE8EE", "C0392B")

# ---------------------------------------------------------------- numbers
if args.draft:
    R = dict(rows="[rows]", attack="[n]", normal="[n]",
             acc="[XX.X%]", f1="[0.XX]", caught="[X of Y]", fp="[N] false alarms", cv="[XX.X%]",
             table=[("Always say 'normal'", "[ ]", "[ ]"), ("Simple rule", "[ ]", "[ ]"),
                    ("Random Forest", "[ ]", "[ ]")],
             importance={"deauth_count": 0.4, "total_frames": 0.2, "unique_targets": 0.15, "deauth_ratio": 0.1,
                         "signal_std": 0.05, "avg_signal": 0.04, "data_count": 0.03, "beacon_count": 0.03},
             finding="[Your finding appears here after you run train.py: did the Random Forest beat the simple rule?]",
             fsize=28,
             image=None)
else:
    if not os.path.exists(args.results):
        raise SystemExit(f"{args.results} not found. Run train.py first (or use --draft).")
    J = json.load(open(args.results))
    res = J["results"]
    rf = res["Random Forest"]
    rule = next(v for k, v in res.items() if k.startswith("Simple rule"))
    (tn, fp_), (fn, tp) = J["confusion_matrix"]
    alarms = f"{fp_} false alarm" + ("" if fp_ == 1 else "s")
    if rf["f1"] >= rule["f1"] + 0.02:
        finding = (f"The Random Forest beat a simple rule: attack F1 {rf['f1']:.2f} vs {rule['f1']:.2f}. "
                   f"It caught {tp} of {tp + fn} attacks with {alarms}.")
    elif rf["f1"] >= rule["f1"] - 0.02:
        finding = (f"The Random Forest only matched a simple rule (attack F1 {rf['f1']:.2f} vs {rule['f1']:.2f}). "
                   f"It caught {tp} of {tp + fn} attacks with {alarms}.")
    else:
        finding = (f"A simple rule did better than the Random Forest here (attack F1 {rule['f1']:.2f} vs "
                   f"{rf['f1']:.2f}). The model caught {tp} of {tp + fn} attacks with {alarms}.")
    here = os.path.dirname(os.path.abspath(args.results))
    fsize = 28
    abl_path = os.path.join(here, "results_ablation.json")
    if os.path.exists(abl_path):          # the optional stress test (train.py --drop ...)
        A = json.load(open(abl_path))
        arf = A["results"]["Random Forest"]
        finding += (f" Without {' and '.join(A['dropped_features'])}, it still scored attack F1 "
                    f"{arf['f1']:.2f} (accuracy {arf['accuracy'] * 100:.1f}%).")
        fsize = 24
    img = args.image or os.path.join(here, "confusion_matrix.png")
    R = dict(rows=f"{J['rows']:,}",
             attack=f"{J['attack']:,}", normal=f"{J['normal']:,}",
             acc=f"{rf['accuracy'] * 100:.1f}%", f1=f"{rf['f1']:.2f}",
             caught=f"{tp} of {tp + fn}", fp=alarms, cv=f"{J['cv_accuracy'] * 100:.1f}%",
             table=[(k.replace("(deauth >= 10/s)", "").strip(), f"{v['accuracy'] * 100:.1f}%", f"{v['f1']:.2f}")
                    for k, v in res.items()],
             importance=J["feature_importance"], finding=finding, fsize=fsize,
             image=img if os.path.exists(img) else None)

DATA_LINE = "Data: a small subset of AWID3, a public Wi-Fi attack dataset."
ETHICS = "all traffic comes from the public AWID3 dataset. Nothing was attacked."

# ---------------------------------------------------------------- poster
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(23.39), Inches(33.11)
s = prs.slides.add_slide(prs.slide_layouts[6])
W, M, G = 23.39, 0.8, 0.4
CW = W - 2 * M


def rect(x, y, w, h, color):
    sh = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(color)
    sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def text(x, y, w, h, content, size=24, bold=False, color=GREY, bullets=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False):
    """content: a string, a list of strings, or a list of runs [(text, bold, color), ...] per paragraph."""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    paras = content if isinstance(content, list) else [content]
    for i, para in enumerate(paras):
        pg = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        pg.alignment = align
        pg.space_after = Pt(8)
        runs = para if isinstance(para, tuple) is False and isinstance(para, list) else [(para, bold, color)]
        for t, b, c in runs:
            r = pg.add_run()
            r.text = t
            r.font.size = Pt(size)
            r.font.bold = b
            r.font.italic = italic
            r.font.name = "Arial"
            r.font.color.rgb = rgb(c)
        if bullets:
            pPr = pg._p.get_or_add_pPr()
            pPr.set("marL", str(int(Inches(0.4))))
            pPr.set("indent", str(-int(Inches(0.4))))
            bu = etree.SubElement(pPr, qn("a:buChar"))
            bu.set("char", "\u2022")
    return tb


def card(x, y, w, h, title, accent=TEAL):
    rect(x, y, w, h, LIGHT)
    rect(x, y, 0.14, h, accent)
    text(x + 0.45, y + 0.2, w - 0.7, 0.75, title, size=34, bold=True, color=NAVY)


# header
rect(0, 0, W, 4.9, NAVY)
text(M, 0.4, CW, 2.5, "Detecting Wi-Fi Deauthentication Floods with Machine Learning", size=68, bold=True, color=WHITE)
text(M, 3.15, CW, 0.65, "A simple wireless intrusion detection and prevention system (WIDS/WIPS) using a Random Forest",
     size=30, color=PALE)
text(M, 4.0, CW, 0.55, f"{args.name}  |  {args.id}  |  Strathmore University  |  BSc Computer Networks and Cybersecurity",
     size=24, color=WHITE)

# row 1
c2 = (CW - G) / 2
y = 5.6
card(M, y, c2, 4.6, "The problem", ORANGE)
text(M + 0.45, y + 1.05, c2 - 0.8, 3.4, [
    "A deauthentication frame tells a device to leave the Wi-Fi network. It is not protected by default, so anyone can forge it.",
    "An attacker can flood these frames to knock users offline, or to force a reconnect and capture the handshake.",
    "A fixed rule like \"more than 10 per second\" misses slow attacks and gives false alarms.",
], size=26, bullets=True)
card(M + c2 + G, y, c2, 4.6, "What I built", TEAL)
text(M + c2 + G + 0.45, y + 1.05, c2 - 0.8, 3.4, [
    "A WIDS that counts what each device sends every second and asks a Random Forest: normal or attack?",
    "When it says attack, it raises an alert.",
    "WIPS option: it also blocks the attacker's MAC address, but never the real access point's own address.",
], size=26, bullets=True)

# pipeline
y = 10.5
text(M, y, CW, 0.75, "How it works", size=36, bold=True, color=NAVY)
steps = [("1  Capture", "Wi-Fi frames from a capture or dataset", TEAL),
         ("2  Features", "Count frames per device, every second", TEAL),
         ("3  Classify", "Random Forest says normal or attack", TEAL),
         ("4  Alert", "Print the alert and save it to a log", ORANGE),
         ("5  Block (WIPS)", "Save and deny the attacker's MAC", ORANGE)]
aw = 0.9
bw = (CW - 4 * aw) / 5
for i, (t1, t2, col) in enumerate(steps):
    bx = M + i * (bw + aw)
    rect(bx, y + 0.95, bw, 2.0, col)
    text(bx + 0.2, y + 1.1, bw - 0.4, 0.7, t1, size=30, bold=True, color=WHITE)
    text(bx + 0.2, y + 1.8, bw - 0.4, 1.1, t2, size=24, color=WHITE)
    if i < 4:
        ar = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(bx + bw + 0.15), Inches(y + 1.55),
                                Inches(aw - 0.3), Inches(0.75))
        ar.fill.solid()
        ar.fill.fore_color.rgb = rgb(NAVY)
        ar.line.fill.background()

# row 3
y = 13.8
c3 = (CW - 2 * G) / 3
h3 = 5.8
card(M, y, c3, h3, "Features", TEAL)
text(M + 0.45, y + 1.05, c3 - 0.8, 3.6, [
    "Frames per second sent", "Deauth frames sent", "Deauth share of its frames", "Beacon frames sent",
    "Data frames sent", "Number of different targets", "Signal strength (average)", "Signal strength (variation)",
], size=22, bullets=True)
text(M + 0.45, y + 5.2, c3 - 0.8, 0.4, "Per device, per 1-second window.", size=20, italic=True)

card(M + c3 + G, y, c3, h3, "Model and data", TEAL)
text(M + c3 + G + 0.45, y + 1.05, c3 - 0.8, 4.6, [
    DATA_LINE,
    f"{R['rows']} device-seconds used: {R['normal']} normal, {R['attack']} attack.",
    "Random Forest: 100 decision trees that vote.",
    "Tested on whole 30-second blocks the model never saw, then checked with 5-fold cross-validation.",
], size=23, bullets=True)

card(M + 2 * (c3 + G), y, c3, h3, "Alert and WIPS action", ORANGE)
text(M + 2 * (c3 + G) + 0.45, y + 1.05, c3 - 0.8, 4.6, [
    "Device flagged in a 1-second window: ALERT printed and saved to alerts.log.",
    "Attacker MAC saved to blocked_macs.txt, only if the model is at least 80% sure.",
    "Optional: deny the MAC on our own hostapd access point.",
    "If the MAC is our own AP (spoofed), alert only. Never block it.",
], size=23, bullets=True)

# row 4: results
y = 20.0
h4 = 6.2
wA, wB = 7.7, 6.3
wC = CW - wA - wB - 2 * G
card(M, y, wA, h4, "Confusion matrix", NAVY)
if R["image"]:
    s.shapes.add_picture(R["image"], Inches(M + 0.55), Inches(y + 1.0), width=Inches(6.4))
else:
    rect(M + 0.55, y + 1.0, 6.4, 4.8, "E3E8ED")
    text(M + 0.55, y + 3.0, 6.4, 1.0, "Insert confusion_matrix.png here", size=24, align=PP_ALIGN.CENTER)

xB = M + wA + G
card(xB, y, wB, h4, "Test results", NAVY)
text(xB + 0.45, y + 1.0, 2.6, 0.9, R["acc"], size=46, bold=True, color=GREEN, anchor=MSO_ANCHOR.MIDDLE)
text(xB + 3.1, y + 1.0, wB - 3.4, 0.9, "accuracy on unseen data", size=20, anchor=MSO_ANCHOR.MIDDLE)
text(xB + 0.45, y + 2.0, 2.6, 0.9, R["f1"], size=46, bold=True, color=GREEN, anchor=MSO_ANCHOR.MIDDLE)
text(xB + 3.1, y + 2.0, wB - 3.4, 0.9, f"attack F1 score (caught {R['caught']}, {R['fp']})",
     size=20, anchor=MSO_ANCHOR.MIDDLE)
# baseline table
ty = y + 3.2
text(xB + 0.45, ty, 3.2, 0.5, "Compared with", size=20, bold=True, color=NAVY)
text(xB + 3.7, ty, 1.0, 0.5, "Acc.", size=20, bold=True, color=NAVY)
text(xB + 4.8, ty, 1.0, 0.5, "F1", size=20, bold=True, color=NAVY)
for i, (nm, a, f) in enumerate(R["table"]):
    last = i == len(R["table"]) - 1
    col = NAVY if last else GREY
    text(xB + 0.45, ty + 0.6 + i * 0.55, 3.2, 0.5, nm, size=20, bold=last, color=col)
    text(xB + 3.7, ty + 0.6 + i * 0.55, 1.1, 0.5, a, size=20, bold=last, color=col)
    text(xB + 4.8, ty + 0.6 + i * 0.55, 1.0, 0.5, f, size=20, bold=last, color=col)
text(xB + 0.45, ty + 2.35, wB - 0.8, 0.5, f"5-fold cross-validation accuracy: {R['cv']}", size=18, italic=True)

xC = xB + wB + G
card(xC, y, wC, h4, "What the model used most", NAVY)
imp = R["importance"]
cd = CategoryChartData()
cd.categories = list(imp.keys())
cd.add_series("Importance", list(imp.values()))
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(xC + 0.3), Inches(y + 1.0),
                        Inches(wC - 0.6), Inches(h4 - 1.3), cd)
ch = gf.chart
ch.has_legend = False
ch.has_title = False
ch.font.size = Pt(16)
ch.font.name = "Arial"
plot = ch.plots[0]
plot.gap_width = 60
plot.has_data_labels = True
plot.data_labels.number_format = "0.00"
plot.data_labels.number_format_is_linked = False
plot.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
plot.data_labels.font.size = Pt(16)
plot.series[0].format.fill.solid()
plot.series[0].format.fill.fore_color.rgb = rgb(TEAL)
ch.category_axis.reverse_order = True
ch.category_axis.tick_labels.font.size = Pt(16)
ch.category_axis.format.line.fill.background()
ch.value_axis.visible = False
ch.value_axis.has_major_gridlines = False
ch.value_axis.maximum_scale = max(imp.values()) * 1.3 if max(imp.values()) > 0 else 1

# finding banner
y = 26.5
rect(M, y, CW, 1.4, NAVY)
text(M + 0.4, y + 0.1, CW - 0.8, 1.2, R["finding"], size=R["fsize"], bold=True, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)

# row 5
y = 28.3
wI = 12.9
wS = CW - wI - G
h5 = 3.9
card(M, y, wI, h5, "What I would improve", ORANGE)
text(M + 0.45, y + 1.0, wI - 0.8, 3.2, [
    "Test on more AWID3 attack types and on traffic I capture myself.",
    "Add features such as sequence numbers to spot spoofed MAC addresses.",
    "Turn on 802.11w (Protected Management Frames) on the AP, which blocks most deauth attacks.",
    "Train and test come from the same few captures, so real-world results may be lower.",
], size=24, bullets=True)
card(M + wI + G, y, wS, h5, "AI use and ethics", NAVY)
text(M + wI + G + 0.45, y + 1.0, wS - 0.8, 3.2, [
    [("AI use: ", True, NAVY), ("I used Claude (Anthropic) to help write and explain the code. "
                                "I ran and tested every script myself and can explain how each part works.", False, GREY)],
    [("Ethics: ", True, NAVY), (ETHICS, False, GREY)],
], size=22)

# footer: dataset citation (+ code link)
foot = "Dataset: AWID3. Chatzoglou, Kambourakis and Kolias, IEEE Access, vol. 9, pp. 34188-34205, 2021."
if args.repo:
    foot += f"    Code: {args.repo}"
text(M, 32.35, CW, 0.5, foot, size=18, color=GREY, italic=True)

prs.save(args.out)
print(f"Saved {args.out}")
