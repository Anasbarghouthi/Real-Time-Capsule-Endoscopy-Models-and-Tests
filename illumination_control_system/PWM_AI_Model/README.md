# PWM Image Controller — Start Here

This folder contains two separate PWM approaches:

1. **General brightness controller (recommended):** opens any supported image, measures spatial
   brightness, and calculates separate PWM values for 1–8 LEDs. Each LED uses a circular light
   region, and overlapping light between neighboring circles is included in the calculation.
   It does not require training and does not depend on image subject.
2. **Previous trained TinyML model:** preserved in `trained_model` with its dataset, training
   scripts, tests, firmware, and generated artifacts.

The YOLO polyp detector is in [full_project](../../full_project/README.md).

## Fastest way to use each function

| What you want | Open or run |
|---|---|
| Upload any image and calculate PWM | `01 Start PWM App.bat` |
| Retrain the previous TinyML model | `02 Train Tiny Model.bat` |
| Manually test the previous TinyML model | `03 Test Tiny Model.bat` |
| Verify the general brightness controller | `04 Verify General Controller.bat` |
| Understand every file and workflow | `PROJECT_MAP.txt` |

## Simple top-level layout

```text
PWM_AI_Model/
|-- 01 Start PWM App.bat              // use the general controller
|-- 02 Train Tiny Model.bat            // train the previous neural model
|-- 03 Test Tiny Model.bat             // manual test of previous neural model
|-- 04 Verify General Controller.bat   // automatic general-controller tests
|-- app.py                             // upload window and CLI
|-- pwm_controller.py                  // brightness and PWM calculation
|-- verify_pwm_controller.py           // automatic tests
|-- PROJECT_MAP.txt                    // complete navigation plan
|-- requirements.txt                   // Python packages
`-- trained_model/                     // all previous model material
```

## General controller formula

```text
next PWM = current PWM × target brightness / measured brightness
```

Choose the LED count from 1 to 8. The image preview shows the overlapping numbered circles.
The result is intentionally compact: overall brightness percentage followed by one PWM
percentage for each LED.

For a physically accurate result, enter the PWM duty cycle used when the image was captured.
Camera exposure and gain should remain fixed. The controller accepts JPG, PNG, BMP, TIFF, GIF,
and WebP images.

Command-line example:

```powershell
python app.py "C:\path\to\image.jpg" --leds 8 --current-pwm 50 --target 50
```

