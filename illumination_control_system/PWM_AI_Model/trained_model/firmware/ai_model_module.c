#include "ai_model_module.h"

#include "pwm_features.h"
#include "pwm_tiny_model.h"

static AiResultMessage error_result(const CameraFrameMessage *frame, AiInferenceStatus status) {
    AiResultMessage result = {0};
    result.protocol_version = PIPELINE_PROTOCOL_VERSION;
    result.status = status;
    result.invalid_frame_probability = 1.0f;
    if (frame != NULL) {
        result.frame_id = frame->frame_id;
        result.timestamp_ms = frame->timestamp_ms;
        result.sensor_ok = frame->sensor_ok;
    }
    return result;
}

AiResultMessage ai_model_process_frame(const CameraFrameMessage *frame) {
    if (frame == NULL || frame->protocol_version != PIPELINE_PROTOCOL_VERSION ||
        frame->pixels == NULL || frame->width == 0 || frame->height == 0 ||
        frame->stride < frame->width) {
        return error_result(frame, AI_INFERENCE_INVALID_MESSAGE);
    }
    if (frame->pixel_format != CAMERA_PIXEL_FORMAT_GRAY8)
        return error_result(frame, AI_INFERENCE_UNSUPPORTED_FORMAT);

    float features[PWM_FEATURE_COUNT];
    if (!pwm_extract_features_u8(
            frame->pixels, frame->width, frame->height, frame->stride, features)) {
        return error_result(frame, AI_INFERENCE_FEATURE_ERROR);
    }

    const PwmAiOutput prediction = pwm_model_predict(features);
    AiResultMessage result = {
        PIPELINE_PROTOCOL_VERSION,
        frame->frame_id,
        frame->timestamp_ms,
        AI_INFERENCE_OK,
        frame->sensor_ok,
        prediction.target_pwm_percent,
        prediction.overexposure_probability,
        prediction.invalid_frame_probability,
        prediction.confidence
    };
    return result;
}
