#ifndef AI_MODEL_MODULE_H
#define AI_MODEL_MODULE_H

#include "pipeline_messages.h"

// Executes feature extraction and the generated TinyML network synchronously.
AiResultMessage ai_model_process_frame(const CameraFrameMessage *frame);

#endif
