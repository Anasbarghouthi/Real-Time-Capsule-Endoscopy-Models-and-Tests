# Tiny PWM MLP v1

This is the first trained microcontroller-oriented baseline.

## Model

- Inputs: 25 image features documented in `feature_scaler.json`
- Hidden layers: 32 and 16 ReLU units
- Outputs: PWM target, overexposure probability, invalid-frame probability, confidence
- Parameters: 1,428
- Float32 weight storage: 5,712 bytes
- Estimated fully quantized INT8 weight storage: 1,428 bytes

## Files

- `tiny_pwm_model_state.pt`: PyTorch state dictionary for continued training.
- `tiny_pwm_model_scripted.pt`: portable desktop inference model.
- `feature_scaler.json`: feature order and normalization constants.
- `metrics.json`: train/validation/test evaluation.
- `training_history.json`: loss per epoch.
- `firmware/pwm_tiny_model.h`: generated, dependency-free C inference implementation.

The model is not approved for hardware or clinical use. Its targets are synthetic and must be
replaced or recalibrated with measurements from the selected camera, LED driver and capsule.
