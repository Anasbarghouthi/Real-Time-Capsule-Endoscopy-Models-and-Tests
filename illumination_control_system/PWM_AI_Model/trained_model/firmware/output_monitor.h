#ifndef OUTPUT_MONITOR_H
#define OUTPUT_MONITOR_H

#include "pipeline_messages.h"

typedef void (*OutputMonitorSink)(const MonitorOutputMessage *message, void *context);

typedef struct {
    PwmSafetyConfig safety_config;
    float previous_pwm;
    OutputMonitorSink sink;
    void *sink_context;
} OutputMonitor;

void output_monitor_init(
    OutputMonitor *monitor,
    PwmSafetyConfig safety_config,
    float initial_pwm,
    OutputMonitorSink sink,
    void *sink_context
);

MonitorOutputMessage output_monitor_process(OutputMonitor *monitor, const AiResultMessage *result);

// Optional desktop/SD-card logger helper. Returns the number of characters that
// would have been written, following snprintf semantics.
int output_monitor_format_text(
    const MonitorOutputMessage *message,
    char *destination,
    size_t destination_size
);

#endif
