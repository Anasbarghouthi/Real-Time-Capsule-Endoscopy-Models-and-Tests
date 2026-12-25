#include "mcu_pipeline.h"

#include "ai_model_module.h"

void mcu_pipeline_init(
    McuPipeline *pipeline,
    PwmSafetyConfig safety_config,
    float initial_pwm,
    OutputMonitorSink sink,
    void *sink_context
) {
    if (pipeline == NULL) return;
    camera_driver_init(&pipeline->driver);
    output_monitor_init(&pipeline->monitor, safety_config, initial_pwm, sink, sink_context);
}

int mcu_pipeline_submit_frame(McuPipeline *pipeline, CameraFrameMessage frame) {
    if (pipeline == NULL) return 0;
    return camera_driver_submit_frame(&pipeline->driver, frame);
}

int mcu_pipeline_process_one(McuPipeline *pipeline, MonitorOutputMessage *output) {
    if (pipeline == NULL) return 0;
    CameraFrameMessage frame;
    if (!camera_driver_take_frame(&pipeline->driver, &frame)) return 0;
    const AiResultMessage result = ai_model_process_frame(&frame);
    const MonitorOutputMessage monitored = output_monitor_process(&pipeline->monitor, &result);
    if (output != NULL) *output = monitored;
    return 1;
}
