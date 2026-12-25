# Dataset Sources for Report

## 1. Local Base Dataset / Kvasir-SEG

- Official page: https://datasets.simula.no/kvasir-seg/
- Direct download: https://datasets.simula.no/downloads/kvasir-seg.zip
- Publication: https://dl.acm.org/doi/10.1007/978-3-030-37734-2_37
- Status in this project:
  - Downloaded and checked during dataset preparation.
  - Not added again to the final combined dataset because its 1000 images already exist in the local `segmented-images` data.
  - Raw downloaded/extracted files were removed after the final dataset was created.

## 2. PolypDB

- Official GitHub: https://github.com/DebeshJha/PolypDB
- OSF dataset page: https://osf.io/pr7ms/
- Direct OSF file: https://osf.io/download/jg32z/
- Preprint: https://arxiv.org/pdf/2409.00045
- Status in this project:
  - Downloaded and extracted during dataset preparation.
  - Added to the final combined YOLO dataset by converting PolypDB masks to bounding boxes.
  - Raw downloaded/extracted files were removed after the final dataset was created.

## 3. PolypGen

- Synapse DOI: https://doi.org/10.7303/syn26376615
- Synapse page: https://www.synapse.org/#!Synapse:syn26376615
- Status in this project:
  - Link saved for the report.
  - Not downloaded automatically because Synapse datasets usually require account login / access through Synapse.
  - Can be added later after manual download.

## 4. KvasirCapsule SEG

- Official page: https://datasets.simula.no/kvasir-capsule-seg/
- Publication: https://arxiv.org/abs/2104.11138
- Related GitHub: https://github.com/DebeshJha/NanoNet
- Status in this project:
  - V4 includes 47 positive frames with boxes derived from the segmentation masks.
    See the [V4 build record](../V2/reports/polyp_v4/README.md) for exclusions and splits.

## Original polyp_v3 preparation

The training data was expanded using publicly available gastrointestinal polyp datasets. The original local data was based on Kvasir-SEG-style polyp images with masks and bounding boxes. To increase dataset size and diversity, PolypDB was downloaded and merged because it contains multi-center, multi-modality polyp images with masks. Each PolypDB mask was converted into a YOLO bounding box. Kvasir-SEG was downloaded for documentation and verification, but it was not duplicated in the final dataset because its images were already present in the local data. PolypGen and KvasirCapsule SEG were saved as future dataset sources because they require separate access/conversion.

## Current Local Training Files

See [Data locations](../../DATA_LOCATIONS.md) for `polyp_v3` and `polyp_v4`.
Each dataset has its own `data.yaml`, `manifest.csv` and `reports/` folder.
