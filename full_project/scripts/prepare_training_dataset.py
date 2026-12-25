"""Audit and stage local polyp data. This script never trains a model.

Inputs are preserved. A new output directory is required on each execution.
Near duplicates are conservatively grouped, not automatically discarded.
Patient independence is NOT established by perceptual similarity grouping.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import random
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
from project_data_paths import image_path
EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.webp'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path, rows):
    if not rows:
        path.write_text('', encoding='utf-8')
        return
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def parse_boxes(path):
    boxes = []
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        values = line.split()
        if len(values) != 5 or values[0] != '0':
            raise ValueError('invalid class or column count')
        x, y, w, h = map(float, values[1:])
        if not all(math.isfinite(v) for v in (x, y, w, h)):
            raise ValueError('nonfinite box')
        if w <= 0 or h <= 0 or min(x-w/2, y-h/2) < -1e-5 or max(x+w/2, y+h/2) > 1.00001:
            raise ValueError('box outside image or zero area')
        boxes.append((x, y, w, h))
    return boxes


def contact_sheet(rows, source, destination):
    canvas = Image.new('RGB', (1000, 220 * math.ceil(len(rows)/5)), 'white')
    draw = ImageDraw.Draw(canvas)
    for i, row in enumerate(rows):
        with Image.open(source / row['original_image']) as original:
            im = original.convert('RGB')
        pen = ImageDraw.Draw(im)
        for x, y, w, h in parse_boxes(source / row['original_label']):
            pen.rectangle(((x-w/2)*im.width, (y-h/2)*im.height,
                           (x+w/2)*im.width, (y+h/2)*im.height), outline='lime', width=3)
        im.thumbnail((196, 180))
        left, top = (i % 5)*200, (i//5)*220
        canvas.paste(im, (left, top))
        draw.text((left, top+182), f"{row['id']} {row['source'][:15]}", fill='black')
        draw.text((left, top+199), f"boxes={row['box_count']} {row['split']}", fill='black')
    canvas.save(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True, help='Original combined dataset with positive and negative manifests')
    parser.add_argument('--output', type=Path, default=image_path('full_project/datasets/polyp_v3'))
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    if output.exists():
        raise SystemExit('Output exists; use a new version directory. No overwriting is supported.')
    for name in ('combined_manifest.csv', 'negative_manifest.csv'):
        if not (source / name).is_file():
            parser.error(f'Missing source manifest {source / name}')
    if not (source / 'images').is_dir() or not (source / 'labels').is_dir():
        parser.error(f'Missing images or labels directory under {source}')
    output.mkdir(parents=True)
    reports = output/'reports'
    reports.mkdir()
    metadata = {}
    for row in read_csv(source/'combined_manifest.csv'):
        metadata[Path(row['image']).as_posix()] = row
    for row in read_csv(source/'negative_manifest.csv'):
        metadata[Path(row['image']).as_posix()] = {
            'source': 'Kvasir', 'source_group': row['class'], 'original_stem': Path(row['source']).stem,
            'box_count': '0'}
    rows, issues = [], []
    paths = sorted(p for p in (source/'images').rglob('*') if p.suffix.lower() in EXTENSIONS)
    for i, path in enumerate(paths):
        if i % 1000 == 0:
            print(f'Auditing {i}/{len(paths)}', flush=True)
        relative = path.relative_to(source)
        label = source/'labels'/path.parent.name/(path.stem+'.txt')
        meta = metadata.get(relative.as_posix(), {})
        row = dict(id=f's{i:05d}', original_image=str(relative), original_label=str(label.relative_to(source)),
                   original_split=path.parent.name, source=meta.get('source', 'unknown'),
                   source_group=meta.get('source_group', 'unknown'), original_stem=meta.get('original_stem', path.stem),
                   modality='conventional_endoscopy', patient_id='', video_id='',
                   patient_independence='unverified', width=0, height=0, box_count=0,
                   file_sha256='', pixel_sha256='', dhash='', blur_score=0.0,
                   status='accepted', reasons='', group='', split='', image='', label='')
        reasons = []
        try:
            row['file_sha256'] = digest(path)
            with Image.open(path) as original:
                original.load()
                im = original.convert('RGB')
            row['width'], row['height'] = im.size
            row['pixel_sha256'] = hashlib.sha256(str(im.size).encode()+im.tobytes()).hexdigest()
            small = np.asarray(im.convert('L').resize((9, 8)), dtype=np.int16)
            bits = (small[:, 1:] > small[:, :-1]).flatten()
            row['dhash'] = f"{sum(int(bit) << j for j, bit in enumerate(bits)):016x}"
            gray = np.asarray(im.convert('L').resize((128, 128)), dtype=np.float32)
            row['blur_score'] = round(float(np.var(gray[1:-1,:-2]+gray[1:-1,2:]+gray[:-2,1:-1]+gray[2:,1:-1]-4*gray[1:-1,1:-1])), 2)
            boxes = parse_boxes(label)
            row['box_count'] = len(boxes)
            if not meta:
                reasons.append('missing_provenance')
            if str(len(boxes)) != meta.get('box_count', str(len(boxes))):
                reasons.append('manifest_box_count_mismatch')
            masks = list((source/'masks'/path.parent.name).glob(path.stem+'.*'))
            if boxes:
                if len(masks) != 1:
                    reasons.append('missing_or_ambiguous_mask')
                else:
                    with Image.open(masks[0]) as mask_file:
                        mask_file.load()
                        mask = np.asarray(mask_file.convert('L')) > 127
                        if mask_file.size != im.size:
                            reasons.append('mask_dimensions_mismatch')
                        elif not mask.any():
                            reasons.append('empty_positive_mask')
                        else:
                            coverage = np.zeros(mask.shape, dtype=bool)
                            for x,y,w,h in boxes:
                                x0=max(0,math.floor((x-w/2)*im.width)-1)
                                x1=min(im.width,math.ceil((x+w/2)*im.width)+1)
                                y0=max(0,math.floor((y-h/2)*im.height)-1)
                                y1=min(im.height,math.ceil((y+h/2)*im.height)+1)
                                coverage[y0:y1,x0:x1]=True
                            if (mask & ~coverage).sum()/mask.sum() > .01:
                                reasons.append('mask_outside_boxes')
        except (OSError, ValueError) as exc:
            reasons.append(f'invalid_sample: {exc}')
        if reasons:
            row['status']='quarantine'
            row['reasons']='; '.join(reasons)
        rows.append(row)
    image_stems = {(p.parent.name,p.stem) for p in paths}
    for label in (source/'labels').rglob('*.txt'):
        if (label.parent.name,label.stem) not in image_stems:
            issues.append({'file':str(label.relative_to(source)), 'reason':'orphan_label'})

    # Exact decoded-pixel duplicates: conflicts quarantine all members.
    exact = defaultdict(list)
    for row in rows:
        if row['status']=='accepted':
            exact[row['pixel_sha256']].append(row)
    for cluster in exact.values():
        signatures = {tuple(parse_boxes(source/r['original_label'])) for r in cluster}
        if len(signatures)>1:
            for row in cluster:
                row.update(status='quarantine', reasons='conflicting_duplicate_annotations')
        else:
            for row in cluster[1:]:
                row.update(status='duplicate', reasons='exact_pixel_duplicate_of_'+cluster[0]['id'])

    usable = [r for r in rows if r['status']=='accepted']
    parent = list(range(len(usable)))
    members = {i: {i} for i in range(len(usable))}
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    def union(i,j):
        left, right = find(i), find(j)
        if left == right:
            return
        parent[right]=left
        members[left].update(members.pop(right))
    # Candidates require both a close 64-bit dHash and similar 32x32 luminance.
    # Complete-linkage grouping prevents long chains of unrelated endoscopy images.
    hashes = [int(r['dhash'],16) for r in usable]
    raw_candidates=[]
    for i, hash_value in enumerate(hashes):
        for j in range(i):
            distance=(hash_value ^ hashes[j]).bit_count()
            if distance<=4:
                raw_candidates.append((distance,j,i))
    candidate_indices={index for _,left,right in raw_candidates for index in (left,right)}
    thumbnails={}
    for index in candidate_indices:
        with Image.open(source/usable[index]['original_image']) as original:
            thumbnails[index]=np.asarray(
                ImageOps.fit(original.convert('L'),(32,32),method=Image.Resampling.BILINEAR),
                dtype=np.float32)
    verified=set()
    near_pairs=[]
    for distance,j,i in raw_candidates:
        mean_absolute_error=float(np.mean(np.abs(thumbnails[i]-thumbnails[j])))
        if mean_absolute_error<=8.0:
            verified.add((min(i,j),max(i,j)))
            near_pairs.append({'first':usable[j]['id'],'second':usable[i]['id'],'dhash_distance':distance,
                               'luminance_mae':round(mean_absolute_error,3),
                               'crossed_original_split':usable[i]['original_split']!=usable[j]['original_split']})
    for _,j,i in sorted(raw_candidates):
        pair=(min(i,j),max(i,j))
        if pair not in verified:
            continue
        left,right=find(i),find(j)
        if left==right:
            continue
        if all((min(a,b),max(a,b)) in verified for a in members[left] for b in members[right]):
            union(left,right)
    clusters=defaultdict(list)
    for i,row in enumerate(usable):
        clusters[find(i)].append(row)
    # Stratify groups by source and presence of target. Patient IDs are unavailable.
    strata=defaultdict(list)
    for members in clusters.values():
        signature='|'.join(sorted({r['source']+':'+r['source_group']+':'+str(r['box_count']>0) for r in members}))
        strata[signature].append(members)
    rng=random.Random(args.seed)
    for groups in strata.values():
        rng.shuffle(groups)
        groups.sort(key=len,reverse=True)
        total=sum(map(len,groups))
        targets={'train':total*.7,'val':total*.15,'test':total*.15}
        counts=Counter()
        for members in groups:
            split=max(targets,key=lambda s:targets[s]-counts[s])
            counts[split]+=len(members)
            for row in members:
                row['split']=split
                row['group']=min(r['id'] for r in members)
    for row in rows:
        if row['status']=='accepted':
            folder=output
            sub=Path(row['split'])
        else:
            folder=output/'quarantine'/row['status']
            sub=Path(row['original_split'])
        for kind,original in [('images',row['original_image']),('labels',row['original_label'])]:
            original=source/original
            if original.exists():
                destination=folder/kind/sub/original.name
                destination.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(original,destination)
                if row['status']=='accepted':
                    row['image' if kind=='images' else 'label']=str(destination.relative_to(output))
        for mask in (source/'masks'/row['original_split']).glob(Path(row['original_image']).stem+'.*'):
            destination=folder/'masks'/sub/mask.name
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(mask,destination)
    write_csv(output/'manifest.csv',rows)
    write_csv(reports/'near_duplicate_candidates.csv',near_pairs)
    write_csv(reports/'orphan_labels.csv',issues)
    write_csv(reports/'quarantine.csv',[r for r in rows if r['status']!='accepted'])
    for split in ('train','val','test'):
        for kind in ('images','labels'):
            (output/kind/split).mkdir(parents=True,exist_ok=True)
    (output/'data.yaml').write_text(f'path: "{output.as_posix()}"\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: polyp\n',encoding='utf-8')
    summary=dict(input_images=len(rows), statuses=dict(Counter(r['status'] for r in rows)),
                 splits=dict(Counter(r['split'] for r in usable)),
                 positive_images=sum(r['box_count']>0 for r in usable),negative_images=sum(r['box_count']==0 for r in usable),
                 sources=dict(Counter(r['source'] for r in usable)),near_duplicate_pairs=len(near_pairs),
                 original_cross_split_near_pairs=sum(p['crossed_original_split'] for p in near_pairs),
                 groups=len(clusters),largest_group=max(map(len,clusters.values()),default=0),
                 seed=args.seed,patient_independence=False,capsule_training_ready=False,training_started=False,
                 limitations=['Conventional-endoscopy sources only; not confirmed cancer labels.',
                              'No verified patient/video identifiers. Splits are provisional.',
                              'Near-duplicate candidates are grouped, not proven duplicates.',
                              'Old models may have seen new test images; not an independent old-model benchmark.',
                              'Blur score is for review only; difficult images are not automatically removed.'])
    (reports/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    sample=[]
    for key in sorted({(r['source'],r['source_group'],r['box_count']>0) for r in usable}):
        candidates=[r for r in usable if (r['source'],r['source_group'],r['box_count']>0)==key]
        sample.extend(rng.sample(candidates,min(3,len(candidates))))
    for start in range(0,len(sample),25):
        contact_sheet(sample[start:start+25],source,reports/f'contact_sheet_{start//25+1}.jpg')
    contact_sheet(sorted(usable,key=lambda r:r['blur_score'])[:25],source,reports/'low_detail_review.jpg')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':
    main()
