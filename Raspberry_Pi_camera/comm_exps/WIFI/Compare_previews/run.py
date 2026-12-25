"""Compare the V1 receiver against the saved V2.09 review on its exact JPEGs."""
import argparse
import csv
import hashlib
import html
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
from Preview_check.run import DATA, AMBER, MINT, font, match, read_boxes
from Laptop_code import receiver
from Respberry_code import pi_sender


def metrics(detections, labels):
    predictions = []
    for det in detections:
        b = det["box"]
        predictions.append((det["confidence"] / 100, (b["x"] + b["width"]/2,
                            b["y"] + b["height"]/2, b["width"], b["height"])))
    hits, extra, missed = match(labels, predictions, .25)
    return dict(boxes=len(predictions), matched=hits, extra=extra, missed=missed,
                confidence="   ".join(f"{d['confidence']:.2f}%" for d in detections) or "No box")


def export(out, number, case, original, labels, versions):
    image_id = f"{number:02}"
    canvas = Image.new("RGB", (1760, 812), "#101f30")
    draw = ImageDraw.Draw(canvas)
    draw.text((28, 12), f"{image_id}    /    {case['source']}", font=font(30, True), fill="white")
    draw.text((1732, 18), f"Reference boxes   {len(labels)}      /      Confidence threshold   25%",
              font=font(22), fill="#bed0df", anchor="ra")
    row = dict(image=image_id, source=case["source"], file=case["file"],
               jpeg_sha256=hashlib.sha256(original.read_bytes()).hexdigest(), targets=len(labels))
    with Image.open(original) as src:
        src.thumbnail((840, 600))
        base = src.convert("RGB")
    w, h = base.size
    for x, (name, im, detections) in zip((28, 892), versions, strict=True):
        expected = base.copy()
        receiver.mark_boxes(expected, detections)
        if im.size != base.size or im.tobytes() != expected.tobytes():
            raise ValueError(f"Preview differs from recorded boxes at {image_id} {name}")
        m = metrics(detections, labels)
        if name == "V2.09" and any(m[k] != int(case[k]) for k in ("matched", "extra", "missed")):
            raise ValueError("Saved V2.09 evaluation did not match this image")
        row.update({name + "_" + k: v for k,v in m.items()})
        row[name + "_detections"] = json.dumps(detections)
        draw.text((x, 66), name, font=font(30, True), fill="white")
        draw.text((x+840, 73), m["confidence"], font=font(23, True), anchor="ra", fill=AMBER)
        draw.rectangle((x, 122, x+839, 721), fill="#050d17")
        canvas.paste(im, (x+(840-w)//2,122+(600-h)//2))
        draw.text((x, 747), "Matched {matched}       Extra {extra}       Missed {missed}".format(**m),
                  font=font(23), fill="#c9dae8")
    canvas.save(out / "Comparisons" / f"{image_id}.png")
    versions[0][1].save(out / "V1_previews" / f"{image_id}.png")
    # Optional reference overlay for the HTML viewer. The saved PNGs stay unmodified.
    rects = []
    for x in (28, 892):
        for cx, cy, bw, bh in labels:
            left, top = x + (840-w)//2 + (cx-bw/2)*w, 122 + (600-h)//2 + (cy-bh/2)*h
            rects.append(f'<rect x="{left}" y="{top}" width="{bw*w}" height="{bh*h}"/>')
    svg = f'<svg viewBox="0 0 1760 812" fill="none" stroke="{MINT}" stroke-width="4" stroke-dasharray="10 6">{"".join(rects)}</svg>'
    return row, svg


def review(out, results):
    page = """<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Wi-Fi box comparison | V1 and V2.09</title>
    <style>
    body{background:#07111c;color:#eef5fc;font:16px/1.45 'Segoe UI',sans-serif;margin:0 auto;
    max-width:1400px;padding:12px 18px 50px}h1{margin:6px 0;font-size:30px}p{max-width:980px}
    a{color:#bad9fc}nav{display:flex;align-items:center;flex-wrap:wrap;gap:8px;position:sticky;top:0;
    background:#07111c;z-index:1;padding:12px 0}nav a{background:#18334c;padding:5px 9px;border-radius:5px;
    text-decoration:none}nav a:hover,nav a:focus{background:#31618a;color:white}
    label{color:#50efc3;margin-right:12px;cursor:pointer}input{accent-color:#50efc3}
    figure{margin:0 0 20px;scroll-margin-top:92px;position:relative}img{display:block;width:100%;border-radius:10px}
    svg{display:none;width:100%;position:absolute;inset:0;pointer-events:none}
    body.labels svg{display:block}b{color:#ffb452}
    </style><body><h1>V1 on the left &nbsp; / &nbsp; V2.09 on the right</h1>
    <p>Both models received the same JPEGs at a 25% confidence threshold.
    <b>Orange</b> shows the actual receiver boxes. Toggle the dashed green dataset labels to check placement.
    Click any pair for the full-size predictions.</p>
    <p>A match requires at least 50% intersection over union with one reference box.
    These 12 frames were chosen for the earlier V2.09 review to illustrate successes and errors.
    They cannot establish which model is more accurate overall.</p>
    <nav><label><input type="checkbox" onchange="document.body.classList.toggle('labels',this.checked)"> Show reference boxes</label>"""
    page += "".join(f'<a href="#i{i:02}">{i:02}</a>' for i in range(1,13))
    page += '<a href="detections.csv">Details CSV</a></nav>'
    for row, overlay in results:
        key = row["image"]
        alt = html.escape(f"{key} {row['source']} V1 and V2.09")
        path = f"Comparisons/{key}.png"
        page += f'<figure id="i{key}"><a href="{path}"><img src="{path}" alt="{alt}"></a>{overlay}</figure>'
    (out / "Open_comparison.html").write_text(page+"</body></html>", encoding="utf-8")
    with (out / "detections.csv").open("x", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=results[0][0].keys())
        writer.writeheader()
        writer.writerows(row for row,_ in results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    old, out = args.previous.resolve(), args.output.resolve()
    with (old / "detections.csv").open(encoding="utf-8-sig", newline="") as f:
        cases = list(csv.DictReader(f))
    if len(cases) != 12 or out.exists():
        raise ValueError("Expected the previous 12 examples and a fresh output folder.")
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        server = receiver.Receiver(("127.0.0.1", 0), tmp, version="V1")
        sender = pi_sender.Sender(*server.address)
        server.start()
        try:
            if not server.ready.wait(120) or not server.model_name.startswith("V1 / "):
                raise RuntimeError(server.error or "V1 did not start")
            print(server.model_name)
            out.mkdir()
            for folder in ("Comparisons", "V1_previews"):
                (out / folder).mkdir()
            with patch.object(pi_sender, "getpass", return_value=server.code), \
                    patch.object(receiver, "mark_boxes", wraps=receiver.mark_boxes) as drawn:
                for i, case in enumerate(cases, 1):
                    key = case["example"]
                    path = old / "Originals" / (key + ".jpg")
                    raw = path.read_bytes()
                    if raw != (DATA / "images/val" / case["file"]).read_bytes():
                        raise ValueError(f"Original changed at {key}")
                    labels = read_boxes(DATA / "labels/val" / Path(case["file"]).with_suffix(".txt"))
                    sender.send(i, raw)
                    frame = server.latest
                    if frame.count != i or (server.folder / frame.name).read_bytes() != raw:
                        raise ValueError("Unexpected receiver frame")
                    v1 = drawn.call_args.args[1]
                    with Image.open(old / "WiFi_previews" / (key + ".png")) as saved:
                        versions = [("V1", frame.preview, v1), ("V2.09", saved, json.loads(case["predictions"]))]
                        result = export(out, i, case, path, labels, versions)
                    results.append(result)
                    print(i, result[0]["V1_confidence"], result[0]["V2.09_confidence"])
        finally:
            sender.close()
            server.stop()
            server.join(10)
    review(out, results)


if __name__ == "__main__":
    main()
