#include "pwm_safety_controller.h"

static float clamp_value(float value, float minimum, float maximum) {
    if (value < minimum) return minimum;
    if (value > maximum) return maximum;
    return value;
}

PwmSafetyResult pwm_apply_safety(
    float predicted_pwm,
    float overexposure_probability,
    float invalid_frame_probability,
    float confidence,
    float previous_pwm,
    int sensor_ok,
    PwmSafetyConfig config
) {
    PwmSafetyResult result = {config.safe_default_pwm, PWM_CONTROL_OK};
    if (!sensor_ok) {
        result.status = PWM_CONTROL_SENSOR_ERROR;
        return result;
    }
    if (invalid_frame_probability >= config.invalid_frame_threshold) {
        result.status = PWM_CONTROL_INVALID_FRAME;
        return result;
    }
    if (confidence < config.minimum_confidence) {
        result.applied_pwm = previous_pwm;
        result.status = PWM_CONTROL_LOW_CONFIDENCE;
        return result;
    }

    float requested = clamp_value(predicted_pwm, config.minimum_pwm, config.maximum_pwm);
    if (overexposure_probability >= config.overexposure_threshold && requested >= previous_pwm)
        requested = previous_pwm - config.maximum_change_per_frame;
    requested = clamp_value(
        requested,
        previous_pwm - config.maximum_change_per_frame,
        previous_pwm + config.maximum_change_per_frame
    );
    result.applied_pwm = clamp_value(requested, config.minimum_pwm, config.maximum_pwm);
    return result;
}

