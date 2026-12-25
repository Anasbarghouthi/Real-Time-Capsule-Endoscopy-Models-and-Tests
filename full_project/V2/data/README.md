# Reviewed additions to polyp_v4

The first V4 snapshot now exists. The original V3-to-V4 examples below are
historical. For the next snapshot, follow [Adding reviewed Pi data later](../reports/polyp_v4/README.md#adding-reviewed-pi-data-later)
to retain the capsule frames and write to a fresh folder.

Keep [reviews.csv](reviews.csv) as a blank template. Copy it to a working
folder alongside the reviewed images and labels in the shared Data area.
Use de-identified filenames and IDs. Store the original footage separately.

## Review the data

1. Record at a fixed target frame rate with the standalone
   `Raspberry_Pi_camera/capture_images.py` script. Keep its timing log.
   Include both typical views and known failure cases
   such as reflections, motion blur, shadows and uniform colors. Record the
   camera settings, lighting, session and source. Keep full videos for replay.
2. Assign each independent session to `train`, `val` or `test` before sampling.
   Keep all frames from one session together. Reuse the same IDs across clips
   from a shared patient, video or capture setup. Keep a final set of sessions
   for testing. Mine difficult examples only from training sessions.
3. Select diverse frames and review the original, unmarked images. Include
   comparable positives and negatives from each source where possible.
   Confirm background images manually. A detector that returned no boxes
   cannot supply a negative label by itself. Exclude uncertain or unreadable
   images until reviewed. Keep artificial track targets separate from real
   polyp annotations and use them for bench evaluation.
4. Record each reviewed JPEG or PNG with a matching YOLO text file. For a
   positive, use one row per verified polyp with class `0` followed by
   normalized center x, center y, width and height. A negative requires an
   explicit empty text file. Use appropriate expert review for endoscopy.
   A polyp label carries no claim about malignancy.

## Fill in the CSV

Paths are absolute or relative to the CSV file. Provide a globally consistent
`session_id` and a reviewer ID. Leave `patient_id` and `video_id` empty if
unavailable. Use unique, de-identified IDs for known groups. Reuse an ID if
the same group appears in another source. Assign only reviewed examples to
the CSV. The example filenames below illustrate the format.

```csv
image,label,source,modality,session_id,patient_id,video_id,split,review,reviewer
images/frame01.jpg,labels/frame01.txt,pi_camera,pi_bench,bench_01,,clip_01,train,negative,R1
images/frame02.jpg,labels/frame02.txt,reviewed_capsule,capsule_endoscopy,exam_20,p_20,vid_20,val,positive,R2
```

## Audit first, build explicitly

Run in PowerShell from `full_project`. Replace the sample path with your
working CSV. The first command reads the V3 manifest and the blank template.
The second checks reviewed additions without writing files.

```powershell
& .\.venv\Scripts\python.exe -B -m V2.prepare_dataset
$reviews = '..\..\Data\images\project_files\full_project\intake\reviews.csv'
& .\.venv\Scripts\python.exe -B -m V2.prepare_dataset --reviews $reviews
```

The check rejects missing reviews, label mismatches, IDs that cross splits,
repeated files and identical decoded RGB pixels. It checks additions against
one another and against accepted V3 manifest hashes. Review visually similar
frames separately. Hash checks alone cannot find every crop, recompressed
copy or adjacent frame. Missing V3 patient and video IDs prevent a guarantee
of patient independence.

After review, this command creates a new dataset in the configured shared
`Data/images/project_files/full_project/datasets/polyp_v4/` folder. Allow
space for a separate copy of V3 and all additions.

```powershell
& .\.venv\Scripts\python.exe -B -m V2.prepare_dataset --reviews $reviews --build
```

The build requires at least one valid addition and a fresh destination.
It preserves accepted V3 files and split assignments, writes labels and
images in YOLO layout and retains available V3 masks. Review the resulting
`manifest.csv`, `data.yaml` and `reports/summary.json`. Run the full dataset
audit before training. The build never launches training or changes the
active model. For test fixtures, `--base` and `--output` override the paths.
