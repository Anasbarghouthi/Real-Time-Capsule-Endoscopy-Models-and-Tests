# Capsule Endoscopy Research Project

This repository brings together an endoscopy image-detection model, camera and
illumination-control experiments, and a 3D-printed test track. This README is a
map for finding the relevant component and its starting point.

The web app uses **V1**. The [Wi-Fi receiver](Raspberry_Pi_camera/comm_exps/WIFI/README.md)
starts with **V2.09**. Stop the receiver to switch models. Both detect
possible polyps for research. The datasets do not establish cancer diagnoses.

### Quick start on the laptop

Run one of these from this folder in PowerShell.

```powershell
make -C Raspberry_Pi_camera/comm_exps/WIFI/Laptop_code
make -C Raspberry_Pi_camera/comm_exps/WIFI/Laptop_code MODEL=V1
make -C full_project status
make -C full_project sweep-report
```

## Find what you need

| I want to… | Start here |
| --- | --- |
| Run the polyp-detection interface | `full_project/app/Start Model App.vbs` and `full_project/app/Stop Model App.vbs` |
| Send camera images by Wi-Fi or radio | [Wi-Fi](Raspberry_Pi_camera/comm_exps/WIFI/README.md) or [ADALM-Pluto](Raspberry_Pi_camera/comm_exps/PLOTO/README.md) |
| Test four LEDs on the Pi with PC or local control | [Illumination bench guide](Raspberry_Pi_camera/illu_exps/README.md) |
| Collect Pi images for fine-tuning | [Capture checklist](full_project/V2/pi_capture/README.md) |
| Compare V1 and V2 models | [Validation results](full_project/V2/sweep/results/comparison.md) |
| Check, train, or evaluate the detector | `full_project/scripts/` and `full_project/README.md` |
| Find the dataset, videos, or results | The sibling `Data/` folder and `DATA_LOCATIONS.md` |
| Change the common data location | `data_paths.json` and `project_data_paths.py` |
| Calculate LED brightness and PWM from an image | `illumination_control_system/PWM_AI_Model/01 Start PWM App.bat` |
| Work on the earlier trained PWM model | `illumination_control_system/PWM_AI_Model/trained_model/` |
| Run the ESP32 illumination controller | `illumination_control_system/illumination_control_system/illumination_control_system.ino` |
| Capture an image from the camera | `ESP32-S3_camera_test/USB_image_transfer/` |
| Test camera image transfer over BLE | `ESP32-S3_camera_test/BLE_image_transfer/README.md` |
| Test infrared LEDs | `ESP32-S3_camera_test/IR_led_test/README.md` |
| Process images and predict PWM without AI | `illumination_control_system/PWM without AI/Image_Processing/` |
| Find the 3D-printed track | `3D_printing/scaled_prototype_v4/` and `3D_printing/README.md` |
| Find the illumination test video | `Data/Videos/Tests/GI illumination and motion trials.mp4` |
| Find standalone reports and documents | `Doc/` |
| Find media migration records and CapCut backups | [Migration archive](migration_archive/README.md) |

## Project map

```text
Graduait Project/
├── Ai model for capsule endoscopy for detection cancer/  ← this Git repository
│   ├── README.md                     Project map and starting points
│   ├── data_paths.json               Location of the sibling Data folder
│   ├── project_data_paths.py         Shared Python path helper
│   ├── DATA_LOCATIONS.md             Detailed data layout and migration notes
│   ├── Doc/                          Standalone PDF reports, source files and guides
│   ├── full_project/                 Detector, training scripts and web app
│   │   ├── app/                      Start and stop the detector interface
│   │   ├── V1/                       Original model verification
│   │   ├── V2/                       Experiments, reports and Pi capture tools
│   │   ├── scripts/                  Dataset checks, training and evaluation
│   │   ├── web_interface/            Browser interface
│   │   ├── configs/                  Training plan and selected model
│   │   ├── docs/                     Dataset sources and training results
│   │   └── runs/                     Existing model weights and run metadata
│   ├── Raspberry_Pi_camera/          Standalone camera capture
│   │   ├── comm_exps/                Wi-Fi and ADALM-Pluto communication
│   │   └── illu_exps/                Pi and laptop illumination controllers
│   ├── illumination_control_system/  Firmware and LED brightness software
│   │   ├── illumination_control_system/ ESP32/PCA9685 sketch
│   │   ├── PWM_AI_Model/             Image-to-PWM app and earlier TinyML model
│   │   └── PWM without AI/           Grayscale and regional PWM calculations
│   ├── ESP32-S3_camera_test/         USB, BLE and infrared LED test folders
│   ├── 3D_printing/                  Colon-track designs, STL and Blender files
│   ├── GI illumination experiment/   Video-generation code and trial timestamps
│   ├── migration_archive/            Media migration scripts, logs and CapCut backups
│   └── repair_capcut_paths.py        Relinks CapCut project 1211 after a data move
└── Data/                             Sibling data folder, outside this Git repository
    ├── images/project_files/         Images, masks, datasets and generated plots
    └── Videos/
        ├── SubVideos/                Three source endoscopy videos
        └── Tests/                    Illumination and motion test video
```

The folder names above reflect the local environment. The sibling `Data/`
folder and a local Python virtual environment are not included automatically
when this repository is pushed or cloned. Arrange access to the required data
and update `data_paths.json` on a new computer. Project files must also be
committed to Git before they appear on the remote repository.

## Images, datasets, and videos

Both detector datasets live under `Data/images/project_files/full_project/datasets/`.

| Model | Dataset | Train | Validation | Test |
| --- | --- | ---: | ---: | ---: |
| V1 | polyp_v3 | 4,507 | 966 | 961 |
| V2.09 | polyp_v4 | 4,829 | 1,023 | 1,021 |

Labels, masks and manifests stay with each dataset. The [V4 build record](full_project/V2/reports/polyp_v4/README.md)
explains the capsule sources and limitations. Its capsule validation frames
are backgrounds only.

The PWM source images and generated dataset are under
`Data/images/project_files/PWM_AI_Model/trained_model/`. USB captures default
to `Data/images/project_files/ESP32-S3_camera_test/images/`; BLE captures
default to `Data/images/project_files/ESP32-S3_camera_test/BLE_image_transfer/images/`.
Training and evaluation plots for new detector runs default to
`Data/images/project_files/full_project/runs/`, together with their weights
and other run files. The all-in-one training launcher uses the same location.
Web-app uploads are processed in memory. Paths explicitly chosen by the user
can override these defaults.

Each camera feature folder has its own firmware, files and Makefile. Open the
folder and run `make` to see the available commands.

The illumination test video has dark and bright regions, moving glare,
exposure changes, and motion tests. Use
`GI illumination experiment/Trial timestamps.txt` to locate each case. The
video was also appended to local CapCut project `1211`. If the Data folder
moves again, update `data_paths.json`, close CapCut, and run
`python repair_capcut_paths.py` to relink that project.

## Reports and documents

Start with the [final report guide](Doc/FINAL_REPORT_GUIDE.md) for the writing prompt,
project equations, verified results, figure sources and bench session template.

Standalone reports and their editable source files are in `Doc/`.

- [Midterm report](Doc/Capsule_Endoscopy_Midterm_Report.docx)
- [AI and mathematical brightness report](Doc/AI_vs_Mathematical_Brightness_Report.pdf)
- [HUSKYLENS K210 report](Doc/HUSKYLENS_K210_Simple_Report.pdf)
- [HUSKYLENS, K210, and ADALM-PLUTO system guide](Doc/HUSKYLENS_K210_ADALM_PLUTO_System_Guide.html)
- [K210 and ADALM-PLUTO integration guide](Doc/K210_ADALM_PLUTO_Integration_Guide.html)
- [Data folder link](Doc/Data_link.txt)

Python bytecode caches are generated automatically and excluded from new Git
commits. The Python virtual environment is managed separately.

## Common commands

Run these from the repository root in PowerShell. The detector commands below
use the existing Windows virtual environment when available.

```powershell
# Check V1 data and audit V2 data without training
& .\full_project\.venv\Scripts\python.exe .\full_project\scripts\train_yolo_model.py --check-only
make -C full_project audit-v4

# Run model checks and local Wi-Fi tests
make -C full_project check
make -C Raspberry_Pi_camera/comm_exps/WIFI/Laptop_code test-model

# Run the general PWM controller tests
& .\full_project\.venv\Scripts\python.exe -B .\illumination_control_system\PWM_AI_Model\verify_pwm_controller.py

# List camera serial ports
python .\ESP32-S3_camera_test\USB_image_transfer\capture_images.py --list-ports
```

Training and evaluation commands, dependencies, hardware setup, and the
limitations of the completed model are described in the component READMEs and
`full_project/docs/`. Hardware capture requires the appropriate sketch,
packages, and serial port. Selecting a file or supplying a command-line path
can intentionally override a script's default location.

## Git and the README

This root `README.md` is the project landing page for Git hosting services.
Commit changes to it as part of your normal Git workflow; subsequent commits
retain it until it is changed or removed. A push sends commits, so edits and
other project files must be committed before they appear remotely.

The [migration archive](migration_archive/README.md) contains local path
records and backups. Review large data, generated artifacts, and any
sensitive material before choosing what to add to a public repository.
