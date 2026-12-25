#ifndef MCU_PIPELINE_H
#define MCU_PIPELINE_H

#include "camera_driver.h"
#include "output_monitor.h"

typedef struct {
    CameraDriver driver;
    OutputMonitor monitor;
} McuPipeline;

void mcu_pipeline_init(
    McuPipeline *pipeline,
    PwmSafetyConfig safety_config,
    float initial_pwm,
    OutputMonitorSink sink,
    void *sink_context
);

// Camera/DMA adapter calls this when a complete luminance frame is ready.
int mcu_pipeline_submit_frame(McuPipeline *pipeline, CameraFrameMessage frame);

// Call repeatedly from the main superloop or an RTOS task. Returns 1 when a
// frame was processed and 0 when no frame was pending.
int mcu_pipeline_process_one(McuPipeline *pipeline, MonitorOutputMessage *output);

#endif
