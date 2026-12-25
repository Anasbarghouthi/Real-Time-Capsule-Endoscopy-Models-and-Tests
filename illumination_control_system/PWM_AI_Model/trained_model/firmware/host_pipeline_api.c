#include "host_pipeline_api.h"

#include "mcu_pipeline.h"

static McuPipeline pipeline;

void host_pipeline_init(float initial_pwm) {
    const PwmSafetyConfig safety = {
        10.0f, // minimum PWM
        90.0f, // maximum PWM
        40.0f, // safe default
        5.0f,  // maximum change per frame
        0.7f,  // overexposure threshold
        0.7f,  // invalid-frame threshold
        0.2f   // minimum confidence
    };
    mcu_pipeline_init(&pipeline, safety, initial_pwm, NULL, NULL);
}

int host_pipeline_process_gray8(
    const uint8_t *pixels,
    size_t width,
    size_t height,
    size_t stride,
    uint32_t frame_id,
    uint32_t timestamp_ms,
    int sensor_ok,
    MonitorOutputMessage *output
) {
    const CameraFrameMessage frame = {
        PIPELINE_PROTOCOL_VERSION,
        frame_id,
        timestamp_ms,
        pixels,
        width,
        height,
        stride,
        CAMERA_PIXEL_FORMAT_GRAY8,
        sensor_ok
    };
    if (!mcu_pipeline_submit_frame(&pipeline, frame)) return 0;
    return mcu_pipeline_process_one(&pipeline, output);
}
