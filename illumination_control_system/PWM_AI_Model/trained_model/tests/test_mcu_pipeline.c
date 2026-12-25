#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "mcu_pipeline.h"

static MonitorOutputMessage observed;
static int sink_calls;

static void capture_result(const MonitorOutputMessage *message, void *context) {
    (void)context;
    observed = *message;
    ++sink_calls;
}

int main(void) {
    const unsigned char frame_pixels[16] = {
        0, 16, 32, 48, 64, 80, 96, 112,
        128, 144, 160, 176, 192, 208, 224, 255
    };
    const PwmSafetyConfig safety = {10.0f, 90.0f, 40.0f, 5.0f, 0.7f, 0.7f, 0.2f};
    McuPipeline pipeline;
    mcu_pipeline_init(&pipeline, safety, 40.0f, capture_result, NULL);

    CameraFrameMessage frame = {
        PIPELINE_PROTOCOL_VERSION,
        42u,
        1234u,
        frame_pixels,
        4u,
        4u,
        4u,
        CAMERA_PIXEL_FORMAT_GRAY8,
        1
    };
    assert(mcu_pipeline_submit_frame(&pipeline, frame) == 1);
    assert(mcu_pipeline_submit_frame(&pipeline, frame) == 0);
    assert(pipeline.driver.dropped_frames == 1u);

    MonitorOutputMessage result;
    assert(mcu_pipeline_process_one(&pipeline, &result) == 1);
    assert(mcu_pipeline_process_one(&pipeline, &result) == 0);
    assert(sink_calls == 1);
    assert(observed.frame_id == 42u);
    assert(observed.protocol_version == PIPELINE_PROTOCOL_VERSION);
    assert(observed.inference_status == AI_INFERENCE_OK);
    assert(observed.predicted_pwm_percent >= 10.0f && observed.predicted_pwm_percent <= 90.0f);
    assert(observed.applied_pwm_percent >= 10.0f && observed.applied_pwm_percent <= 90.0f);

    char text[320];
    assert(output_monitor_format_text(&observed, text, sizeof(text)) > 0);
    assert(strstr(text, "frame=42") != NULL);
    assert(strstr(text, "applied_pwm=") != NULL);
    puts(text);
    puts("MCU pipeline tests passed");
    return 0;
}
