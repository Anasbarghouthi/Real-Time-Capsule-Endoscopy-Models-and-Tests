#include "camera_driver.h"

#include <string.h>

void camera_driver_init(CameraDriver *driver) {
    if (driver == NULL) return;
    memset(driver, 0, sizeof(*driver));
}

int camera_driver_submit_frame(CameraDriver *driver, CameraFrameMessage frame) {
    if (driver == NULL || frame.protocol_version != PIPELINE_PROTOCOL_VERSION ||
        frame.pixels == NULL || frame.width == 0 || frame.height == 0 ||
        frame.stride < frame.width) {
        return 0;
    }
    if (driver->has_pending_frame) {
        ++driver->dropped_frames;
        return 0;
    }
    driver->pending_frame = frame;
    driver->has_pending_frame = 1;
    return 1;
}

int camera_driver_take_frame(CameraDriver *driver, CameraFrameMessage *frame) {
    if (driver == NULL || frame == NULL || !driver->has_pending_frame) return 0;
    *frame = driver->pending_frame;
    driver->has_pending_frame = 0;
    return 1;
}
