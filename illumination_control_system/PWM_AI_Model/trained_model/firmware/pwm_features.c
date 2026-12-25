#include "pwm_features.h"

#include <math.h>
#include <string.h>

static float clamp_float(float value, float minimum, float maximum) {
    if (value < minimum) return minimum;
    if (value > maximum) return maximum;
    return value;
}

int pwm_extract_features_u8(
    const uint8_t *luminance,
    size_t width,
    size_t height,
    size_t stride,
    float output[PWM_FEATURE_COUNT]
) {
    if (luminance == NULL || output == NULL || width == 0 || height == 0 || stride < width)
        return 0;

    uint32_t histogram[256];
    memset(histogram, 0, sizeof(histogram));
    uint64_t sum = 0;
    uint64_t square_sum = 0;
    uint64_t shadow_count = 0;
    uint64_t highlight_count = 0;
    const uint64_t pixels = (uint64_t)width * (uint64_t)height;

    for (size_t y = 0; y < height; ++y) {
        const uint8_t *row = luminance + y * stride;
        for (size_t x = 0; x < width; ++x) {
            const uint32_t value = row[x];
            ++histogram[value];
            sum += value;
            square_sum += value * value;
            if (value <= 10) ++shadow_count;
            if (value >= 245) ++highlight_count;
        }
    }

    for (size_t bin = 0; bin < 16; ++bin) {
        uint64_t bin_count = 0;
        for (size_t value = bin * 16; value < (bin + 1) * 16; ++value)
            bin_count += histogram[value];
        output[bin] = (float)((double)bin_count / (double)pixels);
    }

    const uint64_t p05_target = (pixels * 5 + 99) / 100;
    const uint64_t p95_target = (pixels * 95 + 99) / 100;
    uint64_t cumulative = 0;
    uint32_t p05 = 0;
    uint32_t p95 = 255;
    int p05_found = 0;
    for (uint32_t value = 0; value < 256; ++value) {
        cumulative += histogram[value];
        if (!p05_found && cumulative >= p05_target) {
            p05 = value;
            p05_found = 1;
        }
        if (cumulative >= p95_target) {
            p95 = value;
            break;
        }
    }

    const double mean_pixel = (double)sum / (double)pixels;
    double variance = (double)square_sum / (double)pixels - mean_pixel * mean_pixel;
    if (variance < 0.0) variance = 0.0;

    double laplacian_sum = 0.0;
    double laplacian_square_sum = 0.0;
    uint64_t laplacian_count = 0;
    if (width >= 3 && height >= 3) {
        for (size_t y = 1; y + 1 < height; ++y) {
            for (size_t x = 1; x + 1 < width; ++x) {
                const int center = luminance[y * stride + x];
                const int laplacian =
                    luminance[(y - 1) * stride + x] + luminance[(y + 1) * stride + x]
                    + luminance[y * stride + x - 1] + luminance[y * stride + x + 1]
                    - 4 * center;
                laplacian_sum += laplacian;
                laplacian_square_sum += (double)laplacian * (double)laplacian;
                ++laplacian_count;
            }
        }
    }
    double laplacian_variance = 0.0;
    if (laplacian_count > 0) {
        const double laplacian_mean = laplacian_sum / (double)laplacian_count;
        laplacian_variance = laplacian_square_sum / (double)laplacian_count
            - laplacian_mean * laplacian_mean;
        if (laplacian_variance < 0.0) laplacian_variance = 0.0;
    }

    output[16] = (float)(mean_pixel / 255.0);
    output[17] = (float)p05 / 255.0f;
    output[18] = (float)p95 / 255.0f;
    output[19] = (float)(sqrt(variance) / 255.0);
    output[20] = (float)((double)shadow_count / (double)pixels);
    output[21] = (float)((double)highlight_count / (double)pixels);
    output[22] = log1pf((float)laplacian_variance);
    const size_t long_edge = width > height ? width : height;
    output[23] = clamp_float((float)long_edge / 640.0f, 0.0f, 1.0f);
    output[24] = clamp_float((float)width / (float)height, 0.25f, 4.0f);
    return 1;
}
