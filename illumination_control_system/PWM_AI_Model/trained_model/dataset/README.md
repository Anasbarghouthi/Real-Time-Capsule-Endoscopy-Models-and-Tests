# PWM image-quality control dataset v1

This generated dataset contains **6,434 images** derived from the images in
`PWM_AI_Model/trained_model/source_images`. Source images were not modified. 0 unreadable source images were skipped.

## Purpose

Train an image model to estimate exposure/quality and recommend an LED PWM duty cycle. The
current label policy assumes a nominal 50% duty cycle, a permitted range of 10-90%, and a
target mean luminance of 0.43. These targets are synthetic engineering labels;
they must be calibrated with the real capsule camera, LED driver, thermal limits, tissue
phantom, and clinician-reviewed image-quality measurements before deployment.

## Layout

- `images/{train,val,test}`: generated JPEG images; source split membership is preserved.
- `manifest.csv`: one row per generated image, including features and PWM labels.
- `summary.json`: counts and label distributions.
- `contact_sheet.jpg`: one visual example of every condition.
- `generation_config.json`: exact settings needed to reproduce this version.

## Scenarios

- `black_frame` (extreme_dark)
- `very_dark` (underexposed)
- `dark` (underexposed)
- `slightly_dark` (underexposed)
- `nominal` (nominal)
- `slightly_bright` (overexposed)
- `bright` (overexposed)
- `severely_overexposed` (overexposed)
- `low_contrast_dark` (underexposed_low_contrast)
- `low_contrast_bright` (overexposed_low_contrast)
- `defocus_blur` (quality_degradation)
- `motion_blur` (quality_degradation)
- `sensor_noise` (quality_degradation)
- `compression_artifacts` (quality_degradation)
- `uneven_dark_edges` (nonuniform_illumination)
- `uneven_dark_center` (nonuniform_illumination)
- `specular_glare` (localized_overexposure)
- `red_color_cast` (color_degradation)

Every condition is combined across four resolution tiers: 128, 224, 384, and 640 pixels on
the long edge. Assignment is deterministic and balanced separately inside train/val/test.

## Main labels

- `clearness_score_percent`: combined exposure, clipping, contrast, sharpness, and resolution score.
- `target_pwm_percent`: absolute recommended duty cycle.
- `pwm_delta_percent`: change relative to the 50% nominal setting.
- `pwm_action`: increase, decrease, or hold.
- `overexposure_guard`: reason an increase was limited or PWM was reduced.
- `label_confidence`: reduced for low-resolution, blurred, low-contrast, and black frames.

PWM is intentionally not inferred from clearness alone. Blur and low resolution cannot be
repaired by stronger LEDs, while excessive illumination can destroy detail through clipping.
The target therefore responds primarily to exposure, with explicit highlight protection.

## Leakage control

All variants inherit the existing source split. There is exactly one generated variant per
source image, so no transformed copy crosses from training into validation or test.
