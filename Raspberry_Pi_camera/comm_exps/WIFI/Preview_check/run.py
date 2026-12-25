"""Replay selected V4 validation JPEGs through the Wi-Fi receiver on loopback."""
import argparse
import csv
import html
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont
from Laptop_code import receiver
from Respberry_code import pi_sender

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "full_project"))
from project_data_paths import image_path
from V2.audit_dataset import read_boxes
from V2.metrics import match

DATA = image_path("full_project/datasets/polyp_v4")
REPORT = ROOT / "full_project/V2/experiments/polyp_yolo26s_v2_s09_brightness/validation"
MINT, AMBER = "#50efc3", "#ffb452"


def samples():
    # Use previous validation outcomes to include both successes and errors.
    with (REPORT / "cases.csv").open(encoding="utf-8-sig") as stream:
        cases = list(csv.DictReader(stream))

    def pick(source, counts, n=1):
        group = [row for row in cases if row["source"] == source and
                 tuple(int(row[k]) for k in ("targets", "matched", "extra")) == counts]
        group.sort(key=lambda r: float(r["confidence"]), reverse=True)
        return [group[i * len(group) // n] for i in range(n)]

    return (pick("base_segmented_images", (1, 1, 0), 2) + pick("PolypDB", (1, 1, 0), 2)
            + pick("base_segmented_images", (2, 2, 0)) + pick("base_segmented_images", (3, 3, 0))
            + pick("Kvasir", (0, 0, 0)) + pick("Kvasir-Capsule", (0, 0, 0))
            + pick("PolypDB", (1, 1, 1)) + pick("PolypDB", (1, 0, 1))
            + pick("PolypDB", (1, 0, 0)) + pick("Kvasir-Capsule", (0, 0, 1)))


def font(size, bold=False):
    return ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", size)


def render(out, index, case, frame, detections, truth):
    preview = frame.preview
    with Image.open(DATA / "images/val" / case["file"]) as src:
        src.thumbnail((840, 600))
        reference = src.convert("RGB")
    assert preview.size == reference.size
    assert (preview.tobytes() != reference.tobytes()) == bool(detections)
    w,h = reference.size
    draw = ImageDraw.Draw(reference)
    for x,y,bw,bh in truth:
        draw.rectangle(((x-bw/2)*w, (y-bh/2)*h, (x+bw/2)*w, (y+bh/2)*h), outline=MINT, width=3)
    proposals = []
    for det in detections:
        b = det["box"]
        proposals.append((det["confidence"]/100, (b["x"]+b["width"]/2, b["y"]+b["height"]/2,
                                                   b["width"], b["height"])))
    hits, extra, missed = match(truth, proposals, 0.25)
    if not truth:
        outcome = "False alarm" if extra else "Correct background"
    elif not detections:
        outcome = "Missed polyp"
    elif missed:
        outcome = "Insufficient overlap" if not hits else "Partial match"
    else:
        outcome = "Extra box" if extra else "Matched"
    name = f"{index:02}_{outcome.lower().replace(' ', '_')}"
    preview.save(out / "WiFi_previews" / (name + ".png"))
    scores = "   ".join(f"{d['confidence']:.2f}%" for d in detections) or "No box"
    canvas = Image.new("RGB", (1760, 798), "#101f30")
    draw = ImageDraw.Draw(canvas)
    draw.text((28, 16), f"{index:02}   /   {outcome}", font=font(34, True), fill="white")
    draw.text((1732, 26), f"V2.09     /     {case['source']}     /     polyp_v4 validation",
              font=font(22), fill="#bed0df", anchor="ra")
    for left, title, color, im in ((28, f"Dataset labels   /   {len(truth)}", MINT, reference),
                                   (892, f"Wi-Fi detector   /   {scores}", AMBER, preview)):
        draw.text((left, 78), title, font=font(24, True), fill=color)
        draw.rectangle((left,124,left+839,723), fill="#07111c")
        canvas.paste(im, (left+(840-w)//2,124+(600-h)//2))
    draw.text((28, 744), f"Matched {hits}      Extra {extra}      Missed {missed}",
              font=font(22), fill="white")
    draw.text((1732,744), "Confidence threshold 25%     /     Box overlap (IoU) at least 0.50",
              font=font(22), fill="#bed0df", anchor="ra")
    canvas.save(out / "Comparisons" / (name + ".png"))
    return dict(example=name, outcome=outcome, source=case["source"], file=case["file"],
                reference_boxes=len(truth), predicted_boxes=len(detections), matched=hits,
                extra=extra, missed=missed, scores=scores, predictions=json.dumps(detections))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output.resolve()
    out.mkdir(exist_ok=False)
    for sub in ("Comparisons", "WiFi_previews", "Originals"):
        (out / sub).mkdir()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        server = receiver.Receiver(("127.0.0.1", 0), tmp)
        sender = pi_sender.Sender(*server.address)
        server.start()
        try:
            if not server.ready.wait(120) or not server.model_name.startswith("V2.09 / "):
                raise RuntimeError(server.error or "V2.09 did not start")
            print(server.model_name)
            with patch.object(pi_sender, "getpass", return_value=server.code), \
                    patch.object(receiver, "mark_boxes", wraps=receiver.mark_boxes) as drawn:
                for i, case in enumerate(samples(), 1):
                    path = DATA / "images/val" / case["file"]
                    truth = read_boxes(DATA / "labels/val" / path.with_suffix(".txt").name)
                    sender.send(i, path.read_bytes())
                    frame = server.latest
                    assert frame.count == drawn.call_count == i
                    raw = (server.folder / frame.name).read_bytes()
                    assert raw == path.read_bytes()
                    row = render(out, i, case, frame, drawn.call_args.args[1], truth)
                    (out / "Originals" / (row["example"] + ".jpg")).write_bytes(raw)
                    print(row["example"], row["scores"])
                    rows.append(row)
        finally:
            sender.close()
            server.stop()
            server.join(10)
    with (out / "detections.csv").open("x", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    page = """<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>V2.09 | Wi-Fi preview review</title>
    <style>body{background:#07111c;color:#eef5fc;font:17px/1.5 'Segoe UI',sans-serif;
    margin:32px auto;padding:0 18px;max-width:1240px}h1{margin-bottom:8px}
    a{color:#b3d8ff}img{width:100%;display:block;margin:26px 0 8px;border-radius:9px}
    b{color:#50efc3}strong{color:#ffb452}p{max-width:950px}</style>
    <h1>V2.09 &nbsp; / &nbsp; Wi-Fi detection review</h1>
    <p>Compare <b>dataset boxes on the left</b> with the <strong>receiver preview on the right</strong>.
    Click a comparison to open it at full size. The confidence numbers belong to predicted boxes.</p>
    <p>These 12 validation frames were selected to show successes and errors. They were sent through
    the laptop receiver on loopback. They cannot estimate accuracy or performance on a physical Pi.
    Matching requires at least 50% intersection over union with a reference box.</p>
    <a href="detections.csv">Detection details</a>"""
    for row in rows:
        key = html.escape(row["example"])
        page += (f'<a href="Comparisons/{key}.png"><img src="Comparisons/{key}.png" alt="{key}"></a>'
                 f'<a href="WiFi_previews/{key}.png">Receiver preview</a> &nbsp; / &nbsp; '
                 f'<a href="Originals/{key}.jpg">Original JPEG</a>')
    (out / "Open_review.html").write_text(page+"</html>", encoding="utf-8")


if __name__ == "__main__":
    main()
