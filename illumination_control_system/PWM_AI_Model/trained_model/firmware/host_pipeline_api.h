#ifndef HOST_PIPELINE_API_H
#define HOST_PIPELINE_API_H

#include <stddef.h>
#include <stdint.h>

#include "pipeline_messages.h"

#ifdef _WIN32
#define HOST_API __declspec(dllexport)
#else
#define HOST_API
#endif

// Laptop test adapter for the real MCU pipeline. Not required in embedded builds.
HOST_API void host_pipeline_init(float initial_pwm);

HOST_API int host_pipeline_process_gray8(
    const uint8_t *pixels,
    size_t width,
    size_t height,
    size_t stride,
    uint32_t frame_id,
    uint32_t timestamp_ms,
    int sensor_ok,
    MonitorOutputMessage *output
);

#endif
