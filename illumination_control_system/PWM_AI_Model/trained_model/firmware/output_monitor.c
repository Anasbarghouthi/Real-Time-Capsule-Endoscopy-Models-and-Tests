#include "output_monitor.h"

#include <stdio.h>
#include <string.h>

void output_monitor_init(
    OutputMonitor *monitor,
    PwmSafetyConfig safety_config,
    float initial_pwm,
    OutputMonitorSink sink,
    void *sink_context
) {
    if (monitor == NULL) return;
    monitor->safety_config = safety_config;
    monitor->previous_pwm = initial_pwm;
    monitor->sink = sink;
    monitor->sink_context = sink_context;
}

MonitorOutputMessage output_monitor_process(OutputMonitor *monitor, const AiResultMessage *result) {
    MonitorOutputMessage output;
    memset(&output, 0, sizeof(output));
    output.protocol_version = PIPELINE_PROTOCOL_VERSION;
    if (monitor == NULL || result == NULL) {
        output.inference_status = AI_INFERENCE_INVALID_MESSAGE;
        output.control_status = PWM_CONTROL_SENSOR_ERROR;
        return output;
    }

    const int inference_ok = result->status == AI_INFERENCE_OK;
    const PwmSafetyResult safety = pwm_apply_safety(
        result->target_pwm_percent,
        result->overexposure_probability,
        result->invalid_frame_probability,
        result->confidence,
        monitor->previous_pwm,
        result->sensor_ok && inference_ok,
        monitor->safety_config
    );
    output.frame_id = result->frame_id;
    output.timestamp_ms = result->timestamp_ms;
    output.inference_status = result->status;
    output.predicted_pwm_percent = result->target_pwm_percent;
    output.applied_pwm_percent = safety.applied_pwm;
    output.overexposure_probability = result->overexposure_probability;
    output.invalid_frame_probability = result->invalid_frame_probability;
    output.confidence = result->confidence;
    output.control_status = safety.status;
    monitor->previous_pwm = safety.applied_pwm;
    if (monitor->sink != NULL) monitor->sink(&output, monitor->sink_context);
    return output;
}

int output_monitor_format_text(
    const MonitorOutputMessage *message,
    char *destination,
    size_t destination_size
) {
    if (message == NULL || destination == NULL || destination_size == 0) return -1;
    return snprintf(
        destination,
        destination_size,
        "frame=%lu timestamp_ms=%lu inference_status=%d predicted_pwm=%.3f "
        "applied_pwm=%.3f overexposure=%.6f invalid_frame=%.6f confidence=%.6f "
        "control_status=%d\n",
        (unsigned long)message->frame_id,
        (unsigned long)message->timestamp_ms,
        (int)message->inference_status,
        (double)message->predicted_pwm_percent,
        (double)message->applied_pwm_percent,
        (double)message->overexposure_probability,
        (double)message->invalid_frame_probability,
        (double)message->confidence,
        (int)message->control_status
    );
}
