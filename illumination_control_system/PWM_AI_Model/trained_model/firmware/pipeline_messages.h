#ifndef PIPELINE_MESSAGES_H
#define PIPELINE_MESSAGES_H

#include <stddef.h>
#include <stdint.h>

#include "pwm_safety_controller.h"

#define PIPELINE_PROTOCOL_VERSION 1u

typedef enum {
    CAMERA_PIXEL_FORMAT_GRAY8 = 1
} CameraPixelFormat;

// Zero-copy Driver -> AI message. The pixel buffer must remain valid until
// mcu_pipeline_process_one() returns.
typedef struct {
    uint8_t protocol_version;
    uint32_t frame_id;
    uint32_t timestamp_ms;
    const uint8_t *pixels;
    size_t width;
    size_t height;
    size_t stride;
    CameraPixelFormat pixel_format;
    int sensor_ok;
} CameraFrameMessage;

typedef enum {
    AI_INFERENCE_OK = 0,
    AI_INFERENCE_INVALID_MESSAGE = 1,
    AI_INFERENCE_UNSUPPORTED_FORMAT = 2,
    AI_INFERENCE_FEATURE_ERROR = 3
} AiInferenceStatus;

// AI -> Monitor message.
typedef struct {
    uint8_t protocol_version;
    uint32_t frame_id;
    uint32_t timestamp_ms;
    AiInferenceStatus status;
    int sensor_ok;
    float target_pwm_percent;
    float overexposure_probability;
    float invalid_frame_probability;
    float confidence;
} AiResultMessage;

// Final monitor record. A future adapter can send this to the LED/PWM peripheral.
typedef struct {
    uint8_t protocol_version;
    uint32_t frame_id;
    uint32_t timestamp_ms;
    AiInferenceStatus inference_status;
    float predicted_pwm_percent;
    float applied_pwm_percent;
    float overexposure_probability;
    float invalid_frame_probability;
    float confidence;
    PwmControlStatus control_status;
} MonitorOutputMessage;

#endif
