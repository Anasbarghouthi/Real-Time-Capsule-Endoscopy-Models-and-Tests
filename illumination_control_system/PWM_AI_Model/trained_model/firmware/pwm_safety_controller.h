#ifndef PWM_SAFETY_CONTROLLER_H
#define PWM_SAFETY_CONTROLLER_H

typedef enum {
    PWM_CONTROL_OK = 0,
    PWM_CONTROL_INVALID_FRAME = 1,
    PWM_CONTROL_LOW_CONFIDENCE = 2,
    PWM_CONTROL_SENSOR_ERROR = 3
} PwmControlStatus;

typedef struct {
    float minimum_pwm;
    float maximum_pwm;
    float safe_default_pwm;
    float maximum_change_per_frame;
    float overexposure_threshold;
    float invalid_frame_threshold;
    float minimum_confidence;
} PwmSafetyConfig;

typedef struct {
    float applied_pwm;
    PwmControlStatus status;
} PwmSafetyResult;

PwmSafetyResult pwm_apply_safety(
    float predicted_pwm,
    float overexposure_probability,
    float invalid_frame_probability,
    float confidence,
    float previous_pwm,
    int sensor_ok,
    PwmSafetyConfig config
);

#endif

