"""One-to-one polyp matching and image decisions. Boxes are normalized xywh centers."""
from collections import Counter


def iou(left, right):
    x, y, w, h = left
    a, b, c, d = right
    dx = min(x + w/2, a + c/2) - max(x - w/2, a - c/2)
    dy = min(y + h/2, b + d/2) - max(y - h/2, b - d/2)
    area = max(0, dx) * max(0, dy)
    return area / (w*h + c*d - area) if area else 0.0


def match(truth, predictions, threshold):
    """Assign each ground truth at most once, highest detection confidence first."""
    unmatched = list(truth)
    hits = extras = 0
    for score, box in sorted(predictions, key=lambda p: p[0], reverse=True):
        if score < threshold:
            break
        overlaps = [iou(box, target) for target in unmatched]
        if overlaps and max(overlaps) >= 0.5:
            unmatched.pop(overlaps.index(max(overlaps)))
            hits += 1
        else:
            extras += 1
    return hits, extras, len(unmatched)


def percent(n, d):
    return round(100 * n / d, 3) if d else None


def measure(rows, threshold):
    counts = Counter()
    for row in rows:
        truth = row["truth"]
        hits, extras, misses = match(truth, row["predictions"], threshold)
        counts["box_tp"] += hits
        counts["box_fp"] += extras
        counts["box_fn"] += misses
        flagged = hits + extras > 0
        counts[("tp" if truth else "fp") if flagged else ("fn" if truth else "tn")] += 1
        counts["localized"] += int(hits > 0)
    tp, fp, fn, tn = [counts[key] for key in ("tp", "fp", "fn", "tn")]
    bt, bf, bm = [counts[key] for key in ("box_tp", "box_fp", "box_fn")]
    return dict(threshold=threshold, images=len(rows), tp=tp, fp=fp, fn=fn, tn=tn,
                recall=percent(tp, tp+fn), specificity=percent(tn, tn+fp),
                fpr=percent(fp, fp+tn), precision=percent(tp, tp+fp),
                f1=percent(2*tp, 2*tp+fp+fn),
                localized_recall=percent(counts["localized"], tp+fn),
                box_tp=bt, box_fp=bf, box_fn=bm,
                box_precision=percent(bt, bt+bf), box_recall=percent(bt, bt+bm))
