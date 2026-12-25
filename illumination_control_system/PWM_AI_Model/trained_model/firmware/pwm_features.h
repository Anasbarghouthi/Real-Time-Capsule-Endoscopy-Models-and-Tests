#ifndef PWM_FEATURES_H
#define PWM_FEATURES_H

#include <stddef.h>
#include <stdint.h>

#define PWM_FEATURE_COUNT 25

// Extracts the exact feature order expected by pwm_tiny_model.h from an 8-bit
// luminance frame. Returns 1 on success and 0 for invalid arguments.
int pwm_extract_features_u8(
    const uint8_t *luminance,
    size_t width,
    size_t height,
    size_t stride,
    float output[PWM_FEATURE_COUNT]
);

#endif

