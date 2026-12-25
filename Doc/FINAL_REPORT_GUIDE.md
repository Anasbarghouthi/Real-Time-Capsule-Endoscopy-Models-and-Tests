# Adaptive Illumination and Polyp Detection for Capsule Endoscopy Research

**Final report guide and evidence record** · Use this file from the project root. It follows the [midterm report](Capsule_Endoscopy_Midterm_Report.docx) and extends it through the V2.09 detector and the four Raspberry Pi illumination experiments. The numerical record below is a snapshot. Refresh it when a new run or bench session becomes available.

## One prompt for the final report

Copy the entire block into a session with access to this repository and its sibling Data folder.

```text
Read Doc/FINAL_REPORT_GUIDE.md in full. Use it and the original project evidence it links to write the complete final graduation project report in natural academic English. Produce a new editable Word file in Doc, preserving the midterm and all existing files. Follow an available university template. Otherwise use the chapter plan in this guide, numbered figures, tables and equations, a generated contents page, lists of figures and tables, and IEEE-style citations. Take names and institutional details only from verified project records. Leave missing front matter clearly marked for completion.

First check the current configuration, manifests, saved predictions, run logs, new hardware sessions and original figures. Resolve outdated statements in the midterm against those records. Use a coherent engineering argument from problem and objectives through design, methods, results, limitations and conclusions. Draw the functional block diagram from this guide and clearly distinguish separate experimental paths. Include real project figures with captions and source attribution, a successful detection and a failure, the full model comparison, and the four illumination modes. Define each mathematical symbol and unit, connect each equation to the code, and include worked examples. Report the dataset, split, denominator and operating point with every performance claim. Separate measurements, offline evaluations, simulations, design settings and proposed experiments. Discuss competing explanations and remaining uncertainty.

Verify primary references and cite them where used. Keep internal run and file references in a reproducibility appendix. Do not invent data, patient independence, diagnoses, approvals, hardware trials, citations or end-to-end integration. State missing evidence and how to obtain it. Do not train, change deployment defaults, access hardware or use the held-out test set just to draft the report. Verify arithmetic, captions, references, cross-references and Word layout before delivery. Return the report path and a short list of remaining submission items.
```

## 1. The engineering question

**Can a camera prototype adapt its illumination and image sampling to difficult scenes while preserving useful polyp localization?** Treat this as three related questions. How often does the detector place a box on a labeled polyp? Does its output lead to useful requests for extra frames? Can regional illumination reduce clipping and uneven brightness without destabilizing the camera response?

**Suggested opening.** A camera travelling through a narrow, curved passage can face a bright nearby surface and a poorly illuminated region in the same frame. A detector may respond to the bright region even when its box misses the structure of interest. We developed a bench platform to investigate this interaction between illumination, image transfer and polyp localization. The platform supports regional LED control and a separate detection-driven capture policy. We first evaluated the detector on annotated images, then examined how its responses changed under controlled visual disturbances. The next experimental question is whether these methods improve the images received from the physical prototype.

**Strongest finding.** On the same 1,023 validation images, V2.09 reduced background flags from 56 to 6 relative to V1. Both versions flagged 735 of 741 positive images. Correctly localized images increased from 673 to 674. Most of the observed benefit concerned background rejection. All positive capsule frames were assigned to training. The study cannot estimate sensitivity to polyps in new capsule videos or diagnose malignancy.

### Chapter plan

| Part | What to write and show |
|---|---|
| Front matter | Title, verified authors and supervisor, institution, date, abstract, keywords, abbreviations, contents and figure/table lists. Write the abstract last. Include the comparison above, its split and its principal limitation. |
| 1. Introduction | Explain the imaging problem, define the three questions, and identify the team's contributions in dataset preparation, comparative experiments, communications, feedback and phantom design. |
| 2. Background and related work | Compare conventional and capsule image sources, localization and image classification, exposure feedback, and learned control. Distinguish cited methods from the team's implementation. |
| 3. Requirements and architecture | State design targets, interfaces, hardware assumptions and how each requirement can be tested. Include the block diagram below and a bill of materials. |
| 4. Camera, communication and mechanical design | Explain the ESP32-S3 trials, Raspberry Pi acquisition, Wi-Fi acknowledgements, radio alternative and track geometry. Identify the hardware actually used in each result. |
| 5. Data and polyp detection | Trace labels, exclusions, grouping, transfer learning, loss, V1 evaluation, V2 fine-tuning, selection and example boxes. |
| 6. Illumination control | Derive the rule and neural controller. Explain where decisions run, how duty is constrained and what training labels mean. |
| 7. Experimental methods | State baselines, units of analysis, timing boundaries, matching rule, inclusion criteria and controls before presenting results. |
| 8. Results | Separate detector test, detector validation, replay, transfer logs, synthetic PWM evaluation and any verified new bench trials. Include unfavorable outcomes. |
| 9. Discussion | Explain why a flag can miss a lesion, the effects of source imbalance, glare and changing camera exposure, and uncertainty in small differences. |
| 10. Conclusion and future work | Answer each research question at the level supported by the evidence. Prioritize independent positive videos, paired bench tests and integrated timing. |
| Back matter | References, wiring and component inventory, configurations, complete sweep, split audit, reproducibility record and representative failures. |

### Where evidence lives

Paths in backticks below are relative to the repository root unless an alias is defined. Follow [data_paths.json](../data_paths.json) and [the path helper](../project_data_paths.py) if the project moves. The current media root `M` means `../Data/images/project_files`. `T` means `M/full_project/runs/training`. The V1 weights and training CSV live inside the repository. V2 weights and training CSVs live under `T`. Old absolute paths in logs describe the machine at run time.

Use the original CSV, JSON, saved predictions and matching configuration for numerical claims. Use firmware and software for behavior, then the component guides for context. The midterm documents an earlier stage. The [first milestone](../full_project/V2/reports/first_milestone.md) predates V2 training, and the [V4 build record](../full_project/V2/reports/polyp_v4/README.md) describes dataset preparation only. Migration records, old backups and duplicate files in `Doc` are not additional experiments.

## 2. Functional architecture and materials

Redraw the following as a vector figure for Word. Show each subgraph as a separate experiment. The camera and laptop are reused. There is no demonstrated simultaneous detector, radio and illumination loop.

```mermaid
flowchart TB
  subgraph A["A. Detection and adaptive capture over Wi-Fi"]
    Scene["Scene"] --> Pi["Pi camera and JPEG encoder"]
    Pi -->|JPEG over TLS| PC["Laptop receiver and image storage"]
    PC --> YOLO["YOLO26s V2.09 or V1"]
    YOLO --> UI["Preview with boxes and confidence"]
    YOLO --> Rate["Capture rate policy"]
    Rate -->|Acknowledgement with requested FPS| Pi
  end
  subgraph B["B. Four LED illumination experiment"]
    Frame["Pi captures illuminated scene"] --> Choice{"Decision location"}
    Choice -->|Local| Local["Pi rule or tiny MLP"]
    Choice -->|JPEG over TLS| Remote["Laptop rule or tiny MLP"]
    Remote -->|Four requested duties| Check["Pi validates reply and limits"]
    Local --> Check
    Check -->|I2C| Board["PCA9685"]
    Board --> Drivers["LED drivers and four LEDs"]
    Drivers -->|Light changes next image| Frame
  end
  subgraph C["C. One-way radio experiment"]
    Camera["Pi JPEG"] --> TX["Pluto transmitter"] --> Link["Coax and attenuator"] --> RX["Pluto receiver"] --> Verify["Laptop checks and saves JPEG"]
  end
```

*Figure caption.* Functional paths for adaptive image sampling, regional illumination and radio transfer. An arrow back to the camera represents a command or a physical change to the next exposure. The radio path has no return command.

| Subsystem | Components and evidence | Role and status |
|---|---|---|
| Earlier camera | [DFR1154 ESP32-S3](../ESP32-S3_camera_test/README.md), USB, Bluetooth Low Energy (BLE), infrared LED sketch | Saved transfers and historical controller logs. Keep the infrared GPIO test separate from the external PWM controller. |
| Prototype camera | [Raspberry Pi capture](../Raspberry_Pi_camera/capture_images.py), Picamera2, JPEG and per-experiment Makefiles | Configurable acquisition. Confirm exact Pi board, camera, lens, mounting and power supply from the tested unit. |
| Host | [Application configuration](../full_project/configs/application_model.json), [browser interface](../full_project/docs/README_UI.md), [Wi-Fi receiver](../Raspberry_Pi_camera/comm_exps/WIFI/README.md) | The browser uses V1. Wi-Fi defaults to V2.09 with V1 available. The browser and receiver are separate clients. |
| Compute | Python, PyTorch, Ultralytics YOLO26s, NVIDIA GeForce RTX 3060 Laptop GPU, NumPy, OpenCV | GPU detector training and inference on the laptop. The small illumination model also runs locally on the Pi. |
| Regional lighting | [Pi experiment guide](../Raspberry_Pi_camera/illu_exps/README.md), 16-channel PCA9685, four active-high driver inputs and circular LED arrangement | The Pi writes the PWM board in all four modes. Verify the physical image-to-channel mapping before interpreting a session. |
| Radio | [PLOTO](../Raspberry_Pi_camera/comm_exps/PLOTO/README.md), two ADALM-Pluto units, USB, IIO and Python modem | Separate link designed for an attenuated coaxial bench setup. No measured radio throughput is established here. |
| Fixture | [Scaled V4 phantom](../3D_printing/scaled_prototype_v4/README.md), Blender, printable shells and removable targets | CAD dimensions are design values. Record printing, fit and material separately. The earlier [30 mm fixture](../3D_printing/README.md) serves calibration. |

The [K210 report](HUSKYLENS_K210_Simple_Report.tex) and [integration guide](K210_ADALM_PLUTO_Integration_Guide.html) document alternative architectures. Include them in design trade-offs only if relevant. Check actual purchase and test records before listing parts as deployed.

## 3. Data preparation and traceability

### From masks to targets

The model predicts one class, `0 = polyp`. An image without a target has an empty annotation. For an image of width $W$ and height $H$, use the left, top, right and bottom **edges** of the enclosing rectangle. For integer foreground pixel indices the exclusive far edge is the last included pixel plus one. The YOLO row contains the class ID followed by

$$
(x_c,y_c,w,h)=\left(\frac{x_L+x_R}{2W},\frac{y_T+y_B}{2H},
\frac{x_R-x_L}{W},\frac{y_B-y_T}{H}\right). \tag{1}
$$

Example for explanation only. In a $640\times480$ image, edges $(160,120,320,240)$ give `0 0.375 0.375 0.25 0.25`. This is a rectangle, even when the original mask follows an irregular boundary. See [preparation](../full_project/scripts/prepare_training_dataset.py), [source notes](../full_project/docs/DATASET_SOURCES.md) and [capsule conversion](../full_project/V2/capsule/build.py).

### Audited counts

| Dataset and split | Positive images | Backgrounds | Images | Annotated boxes |
|---|---:|---:|---:|---:|
| polyp_v3 train | 3,457 | 1,050 | 4,507 | 3,509 |
| polyp_v3 validation | 741 | 225 | 966 | 753 |
| polyp_v3 test | 736 | 225 | 961 | 743 |
| polyp_v4 train | 3,504 | 1,325 | 4,829 | 3,556 |
| polyp_v4 validation | 741 | 282 | 1,023 | 753 |
| polyp_v4 test | 736 | 285 | 1,021 | 743 |

V3 comprised 1,000 local Kvasir-SEG-style positive images, 3,934 PolypDB positives and 1,500 Kvasir backgrounds. The project avoided counting the matching Kvasir-SEG download twice. The original sources each contributed only one outcome, so the classifier could exploit acquisition or encoding cues. The [V3 preparation record](../full_project/docs/TRAINING_PREPARATION.md) documents decoded-pixel duplicate checks, box validation and similarity grouping. A 64-bit horizontal difference hash with Hamming distance at most four and a $32\times32$ luminance mean absolute difference at most eight identified candidate pairs. Complete-linkage grouping kept similar images together. This yielded 6,418 groups for 6,434 accepted images. Patient independence remains unknown.

V4 retained all V3 images in their original splits. The capsule importer considered 55 positives with KvasirCapsule-SEG masks and 400 sampled normal clean mucosa frames from Kvasir-Capsule. It used the original JPEGs for both outcomes, thresholded masks at 128 and checked boxes against the published coordinates. Similarity filtering excluded eight positives and eight backgrounds. The resulting 47 positives and 392 backgrounds brought the total to 6,873. The 37 selected videos were assigned as 25 training, six validation and six test videos. All 47 retained positive frames came from **one training video**. PolypGen and Pi captures were excluded from this build.

The [V3 audit](../full_project/V2/reports/dataset_audit.md), [V4 audit](../full_project/V2/reports/polyp_v4/dataset_audit.md) and manifests at `M/full_project/datasets/polyp_v3/manifest.csv` and `M/full_project/datasets/polyp_v4/manifest.csv` support these counts. V4 test reuses the 961 V3 test images and adds 60 capsule backgrounds. It cannot serve as an entirely independent external test. Check for a newer evaluation before submission.

## 4. YOLO26s training and evaluation

### What the team implemented

The team adapted a pretrained Ultralytics YOLO26s detector, prepared one-class data, trained and compared checkpoints, and implemented the image-level and localization analysis. Credit Ultralytics for the network. In the installed model definition, convolution and C3k2 feature extraction lead to SPPF and C2PSA blocks. Upsampling, concatenation and downsampling combine features at strides 8, 16 and 32. A $640\times640$ input therefore gives $80\times80$, $40\times40$ and $20\times20$ feature grids. Real images may be resized and padded. Describe grid sizes for the square example only. The end-to-end head uses a one-to-one prediction branch at inference.

For verification, the [selected validation record](../full_project/V2/experiments/polyp_yolo26s_v2_s09_brightness/validation/summary.json) records Ultralytics 8.4.163 and PyTorch 2.14.0+cu130. Under `full_project/.venv/Lib/site-packages/ultralytics/` inspect `cfg/models/26/yolo26.yaml`, `nn/tasks.py`, `nn/modules/head.py`, `utils/loss.py` and `utils/metrics.py`. Preserve the version when describing the equations. The model YAML sets `end2end: True` and `reg_max: 1`. The run CSVs explicitly record `train/l1_loss` and `val/l1_loss`.

### Detector equations

For predicted rectangle $B$ and target $G$, intersection over union (IoU) measures overlap. Complete IoU (CIoU) also penalizes center displacement and aspect mismatch.

$$
J=\frac{|B\cap G|}{|B\cup G|},\qquad
\mathrm{CIoU}=J-\frac{\rho^2(b,g)}{c^2+\epsilon}-\alpha v,
\quad v=\frac{4}{\pi^2}\left(\arctan\frac{w_G}{h_G}-\arctan\frac{w_B}{h_B}\right)^2,
\quad \alpha=\frac{v}{1-J+v+\epsilon}. \tag{2}
$$

Here $b,g$ are centers, $\rho$ is Euclidean distance, $c$ is the diagonal of their smallest enclosing rectangle, $w,h$ are box dimensions and $\epsilon$ avoids division by zero. Training uses CIoU. The project's validation matching uses ordinary IoU.

Let $q_i$ be the assigned soft class target, $p_i=\sigma(z_i)$ the predicted class probability, $F$ the foreground candidates and $Q=\max(1,\sum_i q_i)$. For this single-class detector, the following equations summarize the code before batch scaling. The four components of $d_i$ are distances from a grid point to box edges after stride conversion, normalized horizontally by input width and vertically by input height.

$$
\begin{aligned}
L_{\rm cls}&=-Q^{-1}\sum_i[q_i\ln p_i+(1-q_i)\ln(1-p_i)],\\
L_{\rm box}&=Q^{-1}\sum_{i\in F}q_i(1-\mathrm{CIoU}_i),\\
L_{\rm dist}&=(4Q)^{-1}\sum_{i\in F}q_i\|\hat d_i-d_i\|_1,\\
L_{\rm branch}&=7.5L_{\rm box}+0.5L_{\rm cls}+1.5L_{\rm dist}.
\end{aligned} \tag{3}
$$

The gains above apply to V2.09. Trial 10 used a box gain of 10. The configuration key `dfl` multiplies the distance term, but `BboxLoss` takes its normalized L1 branch when `reg_max=1`. A description of distribution focal loss as the executed regression objective would misrepresent this run.

In `E2ELoss`, the one-to-many and one-to-one branches have separate assignments. With $u$ completed criterion updates and $E$ configured epochs, their weighted objective is

$$
a_u=0.1+0.7\max\left(1-\frac{u}{\max(E-1,1)},0\right),\quad
L=a_u L_{\rm many}+(1-a_u)L_{\rm one}. \tag{4}
$$

The one-to-many gain starts at 0.8 and approaches 0.1 over the configured schedule. The logged detached components come from the one-to-one branch. Their sum alone does not reproduce the full training objective.

For the AdamW fine-tuning runs, a parameter with weight decay $\lambda$ follows the simplified update

$$
\theta_t=(1-\eta_t\lambda)\theta_{t-1}
-\eta_t\frac{\hat m_t}{\sqrt{\hat v_t}+\epsilon}. \tag{5}
$$

Here $\hat m_t,\hat v_t$ are bias-corrected first and second moments of the gradient. The learning rate $\eta_t$ changes with warm-up and scheduling. Parameter groups can have different decay. Use recorded learning-rate columns for plots.

### Training lineage

| Stage | Initialization and settings | Evidence and decision |
|---|---|---|
| V1 | `yolo26s.pt`, polyp_v3, 640 pixels, batch 8, seed 42, optimizer auto, patience 20 | [Arguments](../full_project/runs/training/polyp_yolo26s_v1/args.yaml) and [100 epochs](../full_project/runs/training/polyp_yolo26s_v1/results.csv). Preserved as the browser baseline. |
| First completed V2 | V1 best weights, polyp_v4, same size, batch and seed. Up to 40 epochs, patience 10. Auto selected AdamW at 0.002. | [Configuration](../full_project/V2/configs/training.json), [training log](../full_project/V2/experiments/stage1_20261220_054645_708/training.log). Peak validation mAP50–95 was 0.78466 at epoch 1. Early stopping ended training at epoch 11 with 0.76082. The early peak motivated a lower-rate experiment. Its cause is uncertain. |
| V2.01 to V2.10 | Ten separate three-epoch trials initialized from the same first V2 best checkpoint. AdamW, seed 42, batch 8, 640 pixels, weight decay 0.0005, warm-up 0.25 epochs. | [Trial definitions](../full_project/V2/sweep/plan.py) and [selection code](../full_project/V2/sweep/report.py). Trial 01 used initial learning rate 0.0001 and mosaic probability 0.5. Each later trial changed one setting relative to trial 01. |
| V2.09 | `hsv_v=0.6` expands value-channel augmentation. | `T/polyp_yolo26s_v2_s09_brightness/results.csv` gives validation mAP50–95 of 0.81864, 0.81959 and 0.81930. Epoch 2 was best. Its mAP50 was 0.90819. The saved model became the Wi-Fi default. |

The completed parent run is `polyp_yolo26s_v2_fine_tune_20261220_054645_888555`. Its `args.yaml`, `results.csv` and `weights/best.pt` are under `T`. Exclude incomplete launch directories from the comparison. The run-level peak mAP selects the epoch within a run. A separate rule selects the candidate across runs.

### Metrics and operating points

The [validation code](../full_project/V2/metrics.py) sorts predictions by confidence. At confidence $\geq0.25$, it pairs each detection with the highest-IoU unused target if IoU $\geq0.50$. Each annotated box can match once. An extra prediction counts as a box false positive even in an image with one correct match. A positive image with any surviving prediction is an image true positive. Localized recall requires at least one correct match in that image. The [baseline evaluator](../full_project/V2/baseline.py) saved candidates down to 0.01 for threshold analysis.

$$
P=\frac{TP}{TP+FP},\quad R=\frac{TP}{TP+FN},\quad
S=\frac{TN}{TN+FP},\quad F_1=\frac{2TP}{2TP+FP+FN},\quad
R_{\rm loc}=\frac{N_{\rm positive\ images\ with\ a\ match}}{N_{\rm positive\ images}}. \tag{6}
$$

Define TP, FP, TN and FN as true positives, false positives, true negatives and false negatives at the stated level. Compute specificity $S$ on images. For box precision and recall use matched boxes, extra boxes and unmatched annotations. A denominator of zero makes a metric undefined.

$$
AP_\tau \approx \int_0^1 P_{\rm interp}(r,\tau)\,dr,\qquad
\mathrm{mAP}_{50:95}=\frac{1}{10}\sum_{k=0}^{9} AP_{0.50+0.05k}. \tag{7}
$$

This is the single-class form. Ultralytics integrates interpolated precision over recall for each IoU threshold $\tau$. mAP50 uses only $\tau=0.50$. AP summarizes a curve across confidences. Keep it separate from the team's fixed-threshold precision or recall.

### A. V1 on the original polyp_v3 test split

[Evaluation JSON](../full_project/runs/yolo_eval/polyp_yolo26s_v1_test/evaluation_summary.json) and [results notes](../full_project/docs/TRAINING_RESULTS.md) cover 961 images and 743 annotated boxes. Ultralytics evaluation used a 0.001 candidate floor and reported box precision 84.56%, recall 85.20%, mAP50 89.63%, mAP75 86.12% and mAP50–95 81.38%. The separate image check at 0.25 gave TP 725, FP 0, FN 11 and TN 225. Image recall was 98.51% and specificity was 100% on these 225 backgrounds. Do not compare this test row directly with V2.09 validation.

### B. Matched polyp_v4 validation across all versions

All rows below use 741 positive images, 282 backgrounds and 753 annotated boxes. The 57 capsule backgrounds are included in the 282. The team required $FP\leq9$ and $FN\leq8$, matching or improving both first V2 counts. Eligible candidates were ranked by

$$
\mathrm{score}=\frac{S_{\rm image}+P_{\rm box}+R_{\rm loc}}{3}. \tag{8}
$$

All terms are percentages. Ties favor higher localized recall, then fewer background flags, then fewer misses. The score is a project selection criterion. It has no clinical calibration.

| Version | Setting or role | FP | Capsule FP | FN | Localized recall % | Box P % | Box R % | Score | Eligible |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| V1 | Preserved baseline | 56 | 56 | 6 | 90.82 | 76.21 | 89.77 | 82.392 | No |
| V2 | Fine-tuning parent | 9 | 7 | 8 | 89.88 | 76.34 | 89.11 | 87.675 | Yes |
| V2.01 | Reference | 5 | 4 | 10 | 90.69 | 80.26 | 89.64 | 89.726 | No |
| V2.02 | LR 0.000025 | 8 | 6 | 7 | 90.15 | 79.18 | 89.38 | 88.829 | Yes |
| V2.03 | LR 0.00005 | 7 | 6 | 11 | 89.61 | 78.96 | 88.71 | 88.696 | No |
| V2.04 | LR 0.0002 | 6 | 5 | 10 | 89.74 | 79.71 | 88.71 | 89.110 | No |
| V2.05 | LR 0.0004 | 5 | 4 | 10 | 90.28 | 80.91 | 89.51 | 89.807 | No |
| V2.06 | Freeze first 10 layers | 8 | 7 | 6 | 89.61 | 78.09 | 88.98 | 88.287 | Yes |
| V2.07 | Mosaic off | 1 | 0 | 11 | 89.47 | 81.42 | 88.45 | 90.179 | No |
| V2.08 | Rotation 30 degrees | 13 | 7 | 13 | 89.74 | 79.76 | 88.98 | 88.299 | No |
| **V2.09** | **HSV value 0.6** | **6** | **4** | **6** | **90.96** | **80.07** | **90.17** | **89.634** | **Yes** |
| V2.10 | Box gain 10 | 5 | 4 | 10 | 90.42 | 80.12 | 89.38 | 89.588 | No |

Sources include the [comparison CSV](../full_project/V2/sweep/results/comparison.csv), [selection summary](../full_project/V2/sweep/results/comparison.md), [changed frames](../full_project/V2/sweep/results/changed_frames.csv) and [V2.09 thresholds](../full_project/V2/experiments/polyp_yolo26s_v2_s09_brightness/validation/thresholds.csv).

**Worked example.** V2.09 had image TP 735, FP 6, FN 6 and TN 276. Thus $S=276/282=97.87\%$ and $R=735/741=99.19\%$. Only $674/741=90.96\%$ had a matched box. The gap consists of 61 flagged positives with no matching box. At box level $P=679/(679+169)=80.07\%$ and $R=679/(679+74)=90.17\%$. A frame with several polyps may contribute multiple box matches.

**Interpretation.** V2.07 had the highest unrestricted score but missed 11 positives. V2.09 recovered five of the parent's misses and introduced three new ones. It cleared five false alarms and introduced two. Relative to V1 the background rate fell from 19.86% to 2.13%, an absolute decrease of 17.73 percentage points. V2.09 still flagged four of eight solid-color controls. These results come from a single seed and repeated selection on one validation set. They do not isolate a causal effect of brightness augmentation or establish performance on the reserved V4 test split. No V2.09 test evaluation was found in this snapshot.

**Why the camera viewer sometimes shows a large square.** The [diagnostic report](../full_project/V2/reports/first_milestone.md) records a four-JPEG check using V1. Direct inference, the browser endpoint and the Wi-Fi worker agreed. An orange control produced a nearly full-frame box with 52.45% confidence before drawing. This supports a model response on that control. The original Pi session was unavailable, so its individual errors cannot be reconstructed.

## 5. Camera, communications and mechanical design

### Recorded ESP32-S3 transfers

The [USB experiment](../ESP32-S3_camera_test/USB_image_transfer/README.md) and [BLE experiment](../ESP32-S3_camera_test/BLE_image_transfer/README.md) used different receivers. The media archive contains 84 USB JPEGs and 41 BLE PNGs. The [USB duty log](../../Data/images/project_files/ESP32-S3_camera_test/illumination_duty.csv) contains 82 timestamped rows, including one isolated capture. The difference between file and log counts should remain visible.

Split receipt sequences at gaps longer than ten seconds. For $N\geq2$ successful saves with receiver timestamps $t_1,\ldots,t_N$ in seconds, the observed rate is

$$
f_{\rm saved}=\frac{N-1}{t_N-t_1},\qquad \overline{\Delta t}=\frac{1}{f_{\rm saved}}. \tag{9}
$$

| USB sequence on 12 December 2026 | Images | Intervals | Elapsed seconds | Saved frames/s |
|---|---:|---:|---:|---:|
| 15:41:51 | 40 | 39 | 98.296 | 0.397 |
| 15:45:35 | 41 | 40 | 100.833 | 0.397 |

Both intervals averaged about 2.52 s per saved image. Active channel commands spanned 11–60% across 82 records. These timestamps include capture and receiver work. They cannot isolate link delay. The BLE files support a transfer demonstration. A matched BLE timing comparison remains open. Do not assign these rates to the Pi.

### Raspberry Pi and Wi-Fi

The [receiver](../Raspberry_Pi_camera/comm_exps/WIFI/Laptop_code/receiver.py) uses TLS, saves the original JPEG and returns a rate command in the acknowledgement. The [detector process](../Raspberry_Pi_camera/comm_exps/WIFI/Laptop_code/detector.py) supplies the preview boxes. A repeated saved frame cannot extend the boost. The sender waits for acknowledgement before requesting the next image. The example capture configuration is $640\times480$ at JPEG quality 85.

Let $t_h$ be the most recent time a new image had a detection at confidence at least 0.25. At the next decision time $t$, the default request in frames per second is

$$
f_{\rm request}(t)=
\begin{cases}
10 & \text{if a hit exists and }t-t_h<3\ \mathrm{s},\\
2 & \text{otherwise}.
\end{cases} \tag{10}
$$

A new hit refreshes $t_h$. The base rate is configurable and the Pi caps the target at 10 fps. Sensor timing, encoding, link delay, saving and inference determine actual throughput. The V2.09 validation record reports median 16.06 ms and 95th percentile 23.957 ms per prediction. These exclude camera acquisition and transfer. A loopback test or $1000/16.06$ cannot establish delivered Wi-Fi fps.

### ADALM-Pluto alternative

The [binary FSK modem](../Raspberry_Pi_camera/comm_exps/PLOTO/Laptop_code/pluto_link.py) sends 256-byte chunks and includes a preamble, identifiers, per-packet and full-image CRC32, and one XOR parity chunk per group of eight data chunks. A received parity chunk permits recovery of one missing data chunk per group. Only the receiver can confirm a reconstructed and saved JPEG. The design uses two copies by default and has no acknowledgement.

For sampling frequency $f_s=2{,}000{,}000$ complex samples/s and four samples per bit, the binary modulation rate is $R_b=f_s/4=500{,}000$ bit/s. The implementation uses a 26-byte preamble including sync, 18-byte header, 256-byte payload, four-byte check and two 96-sample guards. A full slot occupies $N_s=304(8)(4)+192=9{,}920$ samples. For full groups, the ideal payload ceiling is

$$
G_{\rm ideal}=\frac{f_s}{N_s}\frac{8}{9}\frac{256}{2}
\approx 22{,}939\ \mathrm{bytes/s}. \tag{11}
$$

State the assumptions of continuous slots, no losses, full data chunks and no host delays. Report actual goodput from unique, validated JPEG bytes over elapsed wall time when a measured run is available.

### Test fixture

The [scaled design](../3D_printing/scaled_prototype_v4/README.md) assumes a $42\times42$ mm cross-section and 60 mm rigid length. The track has a 75 mm lumen, 95 mm entrance, 4.5 mm wall, 701.6 mm centerline and 178.4 mm minimum bend radius. Six modules split into twelve shells. For width $w$, height $h$ and lumen diameter $D$,

$$
d_{\rm rotation}=\sqrt{w^2+h^2}=59.4\ \mathrm{mm},\qquad
c_{\rm radial}=(D-d_{\rm rotation})/2\approx7.8\ \mathrm{mm}. \tag{12}
$$

This centered, straight-section estimate omits cables, connectors, tolerances and motion through bends. Confirm the full assembly with the clearance gauges. The scaled fixture supports controlled imaging experiments. It does not reproduce anatomical dimensions or establish biological performance.

## 6. Illumination algorithms

### Earlier approaches

The [offline grid calculation](../illumination_control_system/PWM%20without%20AI/Image_Processing/pwm_duty_prediction.py) maps average grayscale $\mu$ on 0–255 to $D_{\min}+(D_{\max}-D_{\min})(1-\mu/255)$. It reports percentages. The [ESP32 firmware](../illumination_control_system/illumination_control_system/illumination_control_system.ino) uses a $2\times4$ grid, channels 0–7, 10% startup, 0–60% range and a nominal 300 ms update interval. For nonzero integer error $e=D_{\rm target}-D_{\rm old}$ its signed step is $\mathrm{sign}(e)\max(1,\lfloor |e|/4\rfloor)$. A zero error holds the duty.

The [desktop brightness controller](../illumination_control_system/PWM_AI_Model/pwm_controller.py) implements a separate analytical method. Gaussian spatial weights give local brightness $B_i$ in percent and a row-normalized overlap matrix $A$. With current duty $D_0$ and target brightness $B^*$, it sets $r_i=D_0B^*/\max(B_i,0.5)$ and solves

$$
(A^\top A+0.12I)d=A^\top r+0.12r. \tag{13}
$$

The solution is clipped to allowed duty limits. This regularizes the coupled estimate toward the independent recommendations. The folder name alone is insufficient evidence that a function runs a neural network.

### Learned image-to-duty model

The [generator](../illumination_control_system/PWM_AI_Model/trained_model/scripts/build_pwm_dataset.py) created one transformed variant per source image, retaining the original 4,507/966/961 split. Exposure, contrast, detail and resolution vary. The supervisory targets were generated by engineering rules. For mean normalized grayscale $m$, highlight fraction $h$ at grayscale $\geq0.96$, and 95th percentile $p_{95}$, the starting duty in percent is

$$
D_0^*=50+92(0.43-m). \tag{14}
$$

If $h\geq0.12$ or $p_{95}\geq0.985$, cap the result at $28-35h$. Otherwise if $h\geq0.025$ or $p_{95}\geq0.94$, cap it at 43. When $m\leq0.035$ and grayscale standard deviation is at most 0.025, apply the generator's black-frame rule $\min(90,\max(72,D^*))$. Finally clip to 10–90%. The deployed controller applies separate protective rules to invalid crops. A label describes the training policy under a nominal 50% starting command. It does not provide an experimentally optimized duty for every scene.

The [features](../illumination_control_system/PWM_AI_Model/trained_model/pwm_ai/features.py) comprise a normalized 16-bin grayscale histogram and nine scalar features. They are mean, 5th and 95th percentiles, standard deviation, fractions at or below 0.04 and at or above 0.96, $\ln(1+\mathrm{Var}(\nabla^2 I))$, long edge divided by 640 capped at one, and width/height clipped to $[0.25,4]$. The Laplacian sums the four axial neighbors and subtracts four times the central pixel. The [model](../illumination_control_system/PWM_AI_Model/trained_model/pwm_ai/model.py) standardizes features with training statistics before the following network.

$$
x'=(x-\mu_{\rm train})/\sigma_{\rm train},\quad
h_1=\mathrm{ReLU}(W_1x'+b_1),\quad h_2=\mathrm{ReLU}(W_2h_1+b_2),
\quad o=\sigma(W_3h_2+b_3). \tag{15}
$$

The $25\rightarrow32\rightarrow16\rightarrow4$ network contains $(25+1)32+(32+1)16+(16+1)4=1{,}428$ parameters. The outputs are normalized duty, overexposure score, invalid-frame score and confidence. Duty is $10+80o_1$ percent. The four outputs represent different quantities. Four LED commands require **four separate crop evaluations**.

The [training script](../illumination_control_system/PWM_AI_Model/trained_model/scripts/train_tiny_mlp.py) used AdamW, learning rate 0.003, weight decay $10^{-5}$, batch 128 and seed 20261031. With duty error $e_D$ on the normalized scale, confidence error $e_c$, and binary cross-entropy (BCE) for the two flags, the mean loss combines

$$
\begin{aligned}
H_\beta(e)&=\begin{cases}e^2/(2\beta)& |e|<\beta,\\ |e|-\beta/2&\text{otherwise},\end{cases}\\
L_{\rm PWM}&=H_{0.03}(e_D)+0.30\,\mathrm{BCE}_{\rm over}
+0.25\,\mathrm{BCE}_{\rm invalid}+0.20H_{0.05}(e_c).
\end{aligned} \tag{16}
$$

The [saved metrics](../illumination_control_system/PWM_AI_Model/trained_model/artifacts/tiny_mlp_v1/metrics.json) record 134 completed epochs and best validation loss 0.007883. For duty errors $e_i$ in percentage points, $\mathrm{MAE}=N^{-1}\sum_i|e_i|$ and $\mathrm{RMSE}=\sqrt{N^{-1}\sum_i e_i^2}$.

| Synthetic split | Samples | MAE (points) | RMSE (points) | Within 2 points | Maximum absolute error (points) |
|---|---:|---:|---:|---:|---:|
| Training | 4,507 | 0.510 | 1.344 | 96.87% | 17.52 |
| Validation | 966 | 0.667 | 1.877 | 94.82% | 22.56 |
| Test | 961 | 0.620 | 1.654 | 94.90% | 16.22 |

The test overexposure F1 was 0.9902. The invalid-frame flag identified all 56 synthetic positives with no false positives. These metrics measure agreement with the generator. A small average duty error can coexist with large errors on individual images. Physical illumination improvement requires a separate experiment.

### Four Raspberry Pi experiments

| Directory under `Raspberry_Pi_camera/illu_exps` | Decision location | Policy | Data crossing the network |
|---|---|---|---|
| `Ras_PC_AI` | PC | Small trained network | Pi sends JPEG and current state, PC returns commands and diagnostics |
| `Ras_PC` | PC | Inverse grayscale | Same request and reply |
| `Ras_AI` | Pi | Same small network | None required |
| `Ras` | Pi | Inverse grayscale | None required |

The [shared policy](../Raspberry_Pi_camera/illu_exps/shared/control.py), [experiment loop](../Raspberry_Pi_camera/illu_exps/shared/experiment.py), [connection code](../Raspberry_Pi_camera/illu_exps/shared/link.py) and [board driver](../Raspberry_Pi_camera/illu_exps/shared/board.py) determine behavior. PC modes use TLS on port 5010 by default. In all modes the Pi captures the frame and writes the board. The YOLO detector controls capture rate in the separate Wi-Fi experiment.

For a $640\times480$ JPEG, the controller converts to grayscale and samples four $240\times240$ squares. In image coordinates with $y$ increasing downwards, the nominal centers are

$$
\theta_i=-135^\circ+90^\circ i,\quad
(x_i,y_i)=(320,240)+0.29(480)(\cos\theta_i,\sin\theta_i),\quad i=0,1,2,3. \tag{17}
$$

The code rounds and bounds each crop origin. Default channels 0, 1, 2 and 3 correspond to upper left, upper right, lower right and lower left. The user specified four LEDs around the camera. The initial angle and channel order are assumptions until an identification run establishes the mapping. The crops overlap.

For regional mean $\mu_i$ and configured ceiling $M$ in percent, the analytical target is $r_i=M(255-\mu_i)/255$. The learned target starts at $\min(M,10+80o_1)$. In priority order, an overexposure score at least 0.7 caps it at $D_i-5$, otherwise an invalid score at least 0.7 selects $\min(10,D_i)$, otherwise confidence below 0.2 holds $D_i$. Both policies apply

$$
D_i^{+}=\mathrm{clip}_{[0,M]}\left(D_i+
\mathrm{clip}_{[-5,5]}(r_i-D_i)\right). \tag{18}
$$

Commands are rounded to two decimals. For example, at $M=60$, mean 85 and old duty 10%, the rule requests 40%, but the next command is 15%. The step is five **percentage points** per update. The default target interval is 0.5 s. After settling at up to 10% duty the camera locks exposure and analogue gain unless automatic exposure is requested.

PCA9685 duty is related to on-time by $D=100t_{\rm on}/T_{\rm PWM}$. With a nominal 25 MHz oscillator and prescale register 5, the [PCA9685 data sheet](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf) and driver give

$$
n=\mathrm{round}(4096D/100),\qquad
f_{\rm PWM}=\frac{25\times10^6}{4096(5+1)}\approx1017.25\ \mathrm{Hz}. \tag{19}
$$

A 15% command corresponds to 614 ticks. Zero uses the driver's full-off behavior. The nominal carrier, controller update interval and image capture rate describe different processes. The 60% default ceiling is a software setting. Physical current, temperature and emitted light require measurements. The Pi rejects late decisions after 2.5 s and requests shutdown after four seconds without updates. If the process or bus fails, the last state can persist.

The [export check](../Raspberry_Pi_camera/illu_exps/tests/check_model.py) compared NumPy inference with TorchScript on 72 images and 288 regional crops. The maximum absolute duty discrepancy was $1.62\times10^{-5}$ percentage points. This checks numerical agreement. The available `Ras_AI/Respberry_code/sessions/20261225_212449_808556/settings.json` identifies the session as `demo`. Exclude it from physical results.

## 7. Replay findings and proposed bench measurements

### Completed offline replay

The [trial timeline](../GI%20illumination%20experiment/Trial%20timestamps.txt) indexes `../Data/Videos/Tests/GI illumination and motion trials.mp4`. Three source clips were reused across 28 twelve-second segments. For the standard disturbance tests, compare the central eight seconds with the same source window. The initial and final two seconds give baseline and recovery. Follow the timeline for speed and freeze exceptions.

The [V1 replay summary](../full_project/V2/experiments/EXP_08_illumination_replay/summary.json) recorded 2,345 flags among 3,360 sampled frames at 10 fps. The [matched windows](../full_project/V2/experiments/EXP_02_threshold_analysis/illumination_trials.csv) show 0/80 flags on clean scene B, 62/80 with moving glare and 80/80 with shadow and glare. Frames were unlabeled and correlated. Report changes in trigger frequency only. These data cannot determine false-positive rates.

In idealized replay the immediate-hit policy sampled 3,212 frames. Requiring two hits to start a boost sampled 3,128. The difference of 84 frames does not quantify power savings or missed lesions. The simulation excluded camera, inference and network delays.

### Proposed experiments still requiring evidence

1. **Paired illumination comparison.** Use the same phantom pose, camera settings, orientation, exposure, channel map, duty ceiling, ambient light and duration for all four modes and a fixed-duty baseline. Vary the order across repeated runs. Include even light, one-sided shadow, glare and combined shadow/glare. Log the initial state and align each command with the following exposure. Treat the session as the replicate.
2. **Communication comparison.** Repeat a common camera setting and stimulus. Count unique images sent and saved, log retries and dropped IDs, and measure from the same clock where possible. Record median and 95th percentile delay. Use a synchronized timebase for one-way measurements or explicitly measure round trip.
3. **Pi dataset collection.** Follow the [collection protocol](../full_project/V2/pi_capture/README.md). It proposes 440 images per setup across five setups, totaling 2,200 images at a target 10 fps. Per setup collect 80 evenly lit, 80 mixed shadow/glare, 60 moving glare, 40 dim, 40 bright, 40 motion/focus, 40 distractor and 60 artificial-target frames. Keep setups 1–3 for development, 4 for validation and 5 for final bench testing. Keep entire sequences together and artificial targets separate from medical annotations.
4. **Independent evaluation.** Freeze weights, operating point and outcome definitions before any further test evaluation. Obtain separately reviewed positive capsule videos from independent sources. Report denominators by source and video. If estimating uncertainty, resample independent sessions or videos where available. Avoid treating adjacent frames as independent patients.

For a proposed image comparison, let $g_p\in[0,1]$ be normalized grayscale at pixel $p$ over a consistent region of $N$ pixels. Let $m_i$ be the four regional means on the same scale and $\bar m$ their average. Quantify extreme pixel fractions and spatial variation.

$$
F_{\rm dark}=\frac{\#\{p:g_p\leq0.04\}}{N},\qquad
F_{\rm bright}=\frac{\#\{p:g_p\geq0.96\}}{N},\qquad
U=\sqrt{\frac14\sum_{i=1}^{4}(m_i-\bar m)^2}. \tag{20}
$$

Lower $U$ indicates more even regional means. A uniformly black image also has low $U$, so show mean intensity, dark and bright fractions and matched images alongside it. Report $\mathrm{Var}(\nabla^2 I)$ as an edge-detail proxy under controlled conditions. Noise and texture affect it. Define the acceptable band and required duration before reporting settling time. To claim an energy difference, measure voltage and current over time and integrate $E\approx\sum_k V_k I_k\Delta t_k$ in joules.

### Session record to append after each experiment

Copy this block below the guide or into a dated note and link it here. Keep the original log and images. For illumination look under `Raspberry_Pi_camera/illu_exps/<mode>/Respberry_code/sessions/<session>/`. Inspect `settings.json` before using `frames.csv`. Four channel rows describe one frame. The Pi's `processing_ms` runs from before capture through the controller decision, ending before the I²C write. The laptop times a different interval. Demo uses simulated frames, dry uses camera input without PWM writes, and a physical test needs evidence that the board and LEDs responded.

```markdown
### Session [ID and date]
- Question and baseline —
- Evidence type and mode, including demo, dry, test or run —
- Operator, software revision, checkpoint hash and configuration —
- Camera, lens, exposure, gain, distance, scene and ambient light —
- Board, driver, channel map, PWM ceiling, starting duty and measured current —
- Protocol, frame size, timebase, requested rate, duration and number of repeats —
- Paths to original frames, settings, timing log and analysis output —
- Inclusion criteria, exclusions, failures and reasons —
- Results with denominators, units and variation between repeats —
- Matched figure IDs and permission to reproduce —
- Interpretation, limitations and next decision —
```

## 8. Figure and table production

Choose images that illustrate the argument. Pair each success with a limitation. Preserve aspect ratio and label annotations and predictions distinctly using both text and line style. Captions should identify source, split, version, threshold, units and whether the image is a rendering or a photograph.

| Proposed figure | Source and preparation |
|---|---|
| 1. Functional diagram | Redraw Section 2 with the same decision locations and feedback arrows. |
| 2. Prototype track | [Assembled CAD view](../../Data/images/project_files/3D_printing/scaled_prototype_v4/v4_scaled_track_assembled.png) and [exploded view](../../Data/images/project_files/3D_printing/scaled_prototype_v4/v4_scaled_track_exploded.png). Label the assumed camera envelope. |
| 3. Dataset composition | Plot the counts from Section 3 by source and split. Make the absence of capsule positives in validation and test visible. |
| 4. Training behavior | Use [V1 training curves](../../Data/images/project_files/full_project/runs/training/polyp_yolo26s_v1/results.png) and separate plots from the [V2 parent CSV](../../Data/images/project_files/full_project/runs/training/polyp_yolo26s_v2_fine_tune_20261220_054645_888555/results.csv) and [V2.09 CSV](../../Data/images/project_files/full_project/runs/training/polyp_yolo26s_v2_s09_brightness/results.csv). Mark selected epochs. Avoid joining independent runs into one time series. |
| 5. Held-out V1 evaluation | [V1 test precision–recall curve](../../Data/images/project_files/full_project/runs/yolo_eval/polyp_yolo26s_v1_test/BoxPR_curve.png) and [test confusion matrix](../../Data/images/project_files/full_project/runs/yolo_eval/polyp_yolo26s_v1_test/confusion_matrix.png). Keep detector and image-level matrices separate. |
| 6. Matched predictions | Use the cases below with columns for annotation, V1 and V2.09. Print confidence and indicate matches. The [preview comparison utility](../Raspberry_Pi_camera/comm_exps/WIFI/Compare_previews/run.py) also supports an illustrative comparison. Verify its selected IDs before captioning. |
| 7. Illumination and triggering | [V1 diagnostic plot](../full_project/V2/experiments/EXP_02_threshold_analysis/diagnostics.png) and the matched scene B windows in Section 7. Identify the stimulus as rendered. |
| 8. Physical lighting | Plot CH0 and CH6 against elapsed receiver time for the second historical USB sequence. Reserve a separate panel for matched Pi photographs when available. |

### Specific paired examples from the validation archive

Use [V1 cases](../full_project/V2/experiments/EXP_03_V1_on_polyp_v4/cases.csv) and [V2.09 cases](../full_project/V2/experiments/polyp_yolo26s_v2_s09_brightness/validation/cases.csv). Each containing directory also has `predictions.jsonl.gz` with `truth` and `predictions` in normalized center-width-height format. Join by `id` to the V4 manifest, resolve the image under the dataset root and invert Equation 1 for the original dimensions. Draw predictions at or above 0.25. Scores below 0.25 explain suppressed boxes and should be labeled as such.

| ID | V1 maximum | V2.09 maximum | What the paired image illustrates |
|---|---:|---:|---|
| `s00002` | 0.938 | 0.922 | Both match the single annotation. |
| `s00025` | 0.443 | 0.422 | V1 matches. V2.09 flags the image but misses the annotation. |
| `s00009` | 0.216 | 0.148 | Neither passes the threshold despite two annotated targets. |
| `v4_9710f3ff9bd52864d60ca103` | 0.709 | 0.146 | A capsule background flag cleared by V2.09. |
| `v4_6130cdfa5ea7260fc5eec7df` | 0.781 | 0.269 | A capsule background still flagged by both. |

These cases were deliberately selected for explanation. Use the complete validation table for comparative estimates. Check dataset terms and attribution before reproducing individual images. Exclude patient identifiers, pairing credentials and personal computer paths from the submitted report.

## 9. Reference starting points

Use primary sources for published methods. Use project records for this team's experiments. The numbers below are working identifiers. Renumber in first-citation order, verify bibliographic details and include only cited sources in the final report.

| ID | Source | Relevant use |
|---|---|---|
| R1 | J. Redmon et al., [You Only Look Once](https://arxiv.org/abs/1506.02640), 2016 | Historical basis for single-stage detection. Use R2 and the local version for YOLO26-specific details. |
| R2 | Ultralytics, [YOLO26 model documentation](https://docs.ultralytics.com/models/yolo26/) and [source repository](https://github.com/ultralytics/ultralytics) | Architecture and end-to-end detection. Pair with the installed version and saved arguments in Section 4. |
| R3 | Z. Zheng et al., [Distance-IoU Loss](https://arxiv.org/abs/1911.08287), 2020 | CIoU geometry in Equation 2. |
| R4 | I. Loshchilov and F. Hutter, [Decoupled Weight Decay Regularization](https://arxiv.org/abs/1711.05101), 2019 | AdamW in Equation 5. |
| R5 | K. Pogorelov et al., [Kvasir](https://doi.org/10.1145/3083187.3083212), 2017 | Conventional endoscopy backgrounds. |
| R6 | D. Jha et al., [Kvasir-SEG](https://arxiv.org/abs/1911.07069), 2020 | Local positive set and segmentation masks. |
| R7 | D. Jha et al., [PolypDB](https://arxiv.org/abs/2409.00045), 2024 preprint | Additional positive images. Distinguish published dataset size from locally accepted counts. |
| R8 | P. H. Smedsrud et al., [Kvasir-Capsule](https://doi.org/10.1038/s41597-021-00920-z), 2021 | Capsule source videos and normal mucosa. |
| R9 | D. Jha et al., [NanoNet](https://arxiv.org/abs/2104.11138), 2021, and the [KvasirCapsule-SEG record](https://datasets.simula.no/kvasir-capsule-seg/) | Capsule annotation provenance. The project used the annotations. NanoNet was not the trained detector. |
| R10 | NXP Semiconductors, [PCA9685 data sheet](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf) | Channel resolution, oscillator and prescaling. |
| R11 | Raspberry Pi, [Picamera2 manual](https://pip-assets.raspberrypi.com/categories/659-raspberry-pi-high-quality-camera/documents/RP-008156-DS-7-picamera2-manual.pdf) | Camera configuration and exposure controls. |
| R12 | Analog Devices, [pyadi-iio buffers](https://analogdevicesinc.github.io/pyadi-iio/buffers/index.html) | Radio sample transfer. Project code defines framing and parity. |

## 10. Final verification before submission

- Record the repository revision and any uncommitted configuration changes. Save the model, dataset manifest and environment identifiers with the report. The V4 manifest SHA-256 is `21f1a2aa42a5bd5f94957719795b1c2d8bc95cd4e8524df80b5377bd658c4bdf`. The selected V2.09 checkpoint SHA-256 is `0a16555a6fd1e59b16fc41c2bbc789755ee3fd52c5f4ad7f0d0e4b230279bd59`. Refresh these for new artifacts.
- Recalculate fixed-threshold metrics from each validation archive with `V2.metrics.measure(rows, 0.25)` and compare against the sweep CSV. Verify that all models used identical frame IDs and targets. For a new experiment retain predictions and record its selection rule.
- Check for later sessions, revised hardware and additional independent evaluations. Keep historical results under their original labels. If a measurement is absent, state that it remains unmeasured.
- Show every figure and table in the text, explain the main observation and give a limitation. Check units, equation numbering, axis labels and reference order in the rendered report.
- Obtain the university cover requirements, team and supervisor details, final component list, permissions and any required review records. A prototype experiment cannot establish clinical safety or diagnostic efficacy.
