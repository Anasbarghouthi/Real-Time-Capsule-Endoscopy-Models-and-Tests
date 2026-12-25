#ifndef CAMERA_DRIVER_H
#define CAMERA_DRIVER_H

#include "pipeline_messages.h"

typedef struct {
    CameraFrameMessage pending_frame;
    int has_pending_frame;
    uint32_t dropped_frames;
} CameraDriver;

void camera_driver_init(CameraDriver *driver);

// Returns 1 if accepted. Returns 0 while the previous frame is still pending.
int camera_driver_submit_frame(CameraDriver *driver, CameraFrameMessage frame);

// Called by the pipeline scheduler, not by application code.
int camera_driver_take_frame(CameraDriver *driver, CameraFrameMessage *frame);

#endif
