#include <assert.h>
#include <math.h>
#include <stdio.h>

#include "pwm_safety_controller.h"
#include "pwm_features.h"
#include "pwm_tiny_model.h"

int main(void) {
    const unsigned char frame[16] = {
        0, 16, 32, 48, 64, 80, 96, 112,
        128, 144, 160, 176, 192, 208, 224, 255
    };
    float extracted[PWM_FEATURE_COUNT];
    assert(pwm_extract_features_u8(frame, 4, 4, 4, extracted) == 1);
    float histogram_sum = 0.0f;
    for (size_t i = 0; i < 16; ++i) histogram_sum += extracted[i];
    assert(fabsf(histogram_sum - 1.0f) < 0.0001f);
    assert(extracted[16] > 0.0f && extracted[16] < 1.0f);

    PwmAiOutput prediction = pwm_model_predict(PWM_FEATURE_MEAN);
    assert(isfinite(prediction.target_pwm_percent));
    assert(prediction.target_pwm_percent >= 10.0f && prediction.target_pwm_percent <= 90.0f);
    assert(prediction.overexposure_probability >= 0.0f && prediction.overexposure_probability <= 1.0f);
    assert(prediction.invalid_frame_probability >= 0.0f && prediction.invalid_frame_probability <= 1.0f);
    assert(prediction.confidence >= 0.0f && prediction.confidence <= 1.0f);

    PwmSafetyConfig config = {10.0f, 90.0f, 40.0f, 5.0f, 0.7f, 0.7f, 0.2f};
    PwmSafetyResult overexposure = pwm_apply_safety(80.0f, 1.0f, 0.0f, 1.0f, 50.0f, 1, config);
    assert(overexposure.status == PWM_CONTROL_OK);
    assert(fabsf(overexposure.applied_pwm - 45.0f) < 0.001f);

    PwmSafetyResult invalid = pwm_apply_safety(90.0f, 0.0f, 1.0f, 1.0f, 50.0f, 1, config);
    assert(invalid.status == PWM_CONTROL_INVALID_FRAME);
    assert(fabsf(invalid.applied_pwm - 40.0f) < 0.001f);

    PwmSafetyResult uncertain = pwm_apply_safety(90.0f, 0.0f, 0.0f, 0.1f, 50.0f, 1, config);
    assert(uncertain.status == PWM_CONTROL_LOW_CONFIDENCE);
    assert(fabsf(uncertain.applied_pwm - 50.0f) < 0.001f);

    puts("firmware tests passed");
    return 0;
}
