#include <Arduino.h>
#include <esp_camera.h>
#include "night_vision_leds.h"

// Use the USB port even when the Arduino menu leaves Serial on UART0.
#if ARDUINO_USB_CDC_ON_BOOT
auto &cameraUsb = Serial;
#elif ARDUINO_USB_MODE
#include <HWCDC.h>
HWCDC cameraUsb;
#else
#error Select Hardware CDC and JTAG under Tools > USB Mode, or enable USB CDC On Boot.
#endif

constexpr framesize_t FRAME_SIZE = FRAMESIZE_VGA;  // 640 x 480
constexpr size_t USB_BLOCK_SIZE = 1024;
constexpr uint32_t USB_BLOCK_TIMEOUT_MS = 2500;

esp_err_t cameraStatus;
bool manualIrOn = false;

esp_err_t initCamera() {
  // DFRobot DFR1154 camera wiring.
  camera_config_t config = {};
  config.pin_pwdn = -1;
  config.pin_reset = -1;
  config.pin_xclk = 5;
  config.pin_sccb_sda = 8;
  config.pin_sccb_scl = 9;
  config.pin_d0 = 16;
  config.pin_d1 = 18;
  config.pin_d2 = 21;
  config.pin_d3 = 17;
  config.pin_d4 = 14;
  config.pin_d5 = 7;
  config.pin_d6 = 6;
  config.pin_d7 = 4;
  config.pin_vsync = 1;
  config.pin_href = 2;
  config.pin_pclk = 15;
  config.xclk_freq_hz = 20000000;
  config.ledc_timer = LEDC_TIMER_0;
  config.ledc_channel = LEDC_CHANNEL_0;

  // RGB565 keeps the automatic illumination controller and transmitted image
  // based on the same high-resolution sensor frames. The computer encodes JPEG.
  const bool hasPsram = psramFound();
  if (!hasPsram) {
    return ESP_ERR_NO_MEM;  // Do not silently downgrade to 320 x 240.
  }
  config.pixel_format = PIXFORMAT_RGB565;
  config.frame_size = FRAME_SIZE;
  config.fb_count = 1;
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  config.fb_location = hasPsram ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
  return esp_camera_init(&config);
}

#include "automatic_lighting.h"

bool sendFrameBytes(const uint8_t *data, size_t length) {
  size_t sent = 0;
  while (sent < length) {
    // The laptop requests the next block after reading the previous one.
    const uint32_t waitingSince = millis();
    while (cameraUsb.read() != 'B') {
      if (millis() - waitingSince >= USB_BLOCK_TIMEOUT_MS) {
        return false;
      }
      delay(1);
    }

    const size_t blockEnd = sent + min(USB_BLOCK_SIZE, length - sent);
    const uint32_t sendingSince = millis();
    while (sent < blockEnd) {
      const size_t written = cameraUsb.write(data + sent, min(size_t(256), blockEnd - sent));
      sent += written;
      if (written == 0) {
        if (millis() - sendingSince >= USB_BLOCK_TIMEOUT_MS) {
          return false;
        }
        delay(1);
      }
    }
  }
  return true;
}

void sendPhoto(bool nightVision) {
  if (cameraStatus != ESP_OK) {
    cameraUsb.printf("CAMERR Camera initialization failed (0x%x). Check camera and OPI PSRAM.\n", unsigned(cameraStatus));
    return;
  }

  const bool useTemporaryIr = nightVision && !manualIrOn;
  if (useTemporaryIr) {
    startNightVisionLighting();
  }

  // Discard a potentially queued frame, then capture under the current light.
  camera_fb_t *frame = esp_camera_fb_get();
  if (frame != nullptr) {
    esp_camera_fb_return(frame);
  }
  frame = esp_camera_fb_get();
  if (useTemporaryIr) {
    stopNightVisionLighting();
  }
  if (frame == nullptr) {
    cameraUsb.println("CAMERR Camera did not produce a frame.");
    return;
  }

  const size_t length = frame->len;
  // The PWM values cannot change while this frame is being captured or sent.
  // Send metadata before the binary header so it never interrupts image bytes.
  cameraUsb.printf("CAMDUTY %s %u", (pwmReady && autoMode) ? "automatic" : "unavailable",
                   (manualIrOn || useTemporaryIr) ? 1u : 0u);
  if (pwmReady && autoMode) {
    for (unsigned channel = 0; channel < PCA_CHANNEL_COUNT; ++channel) {
      cameraUsb.printf(" %u", dutyPercent[channel]);
    }
  }
  cameraUsb.println();
  // The size tells the receiver exactly where the binary frame ends.
  if (frame->buf != nullptr && frame->format == PIXFORMAT_JPEG && length >= 4) {
    cameraUsb.printf("CAMJPEG_BLOCK %u\n", unsigned(length));
  } else if (frame->buf != nullptr && frame->format == PIXFORMAT_RGB565 &&
             frame->width > 0 && frame->height > 0 && length == frame->width * frame->height * 2) {
    cameraUsb.printf("CAMRGB565_BLOCK %u %u %u\n",
                     unsigned(frame->width), unsigned(frame->height), unsigned(length));
  } else {
    esp_camera_fb_return(frame);
    cameraUsb.println("CAMERR Camera returned an invalid color frame.");
    return;
  }
  sendFrameBytes(frame->buf, length);
  esp_camera_fb_return(frame);
}

void setup() {
#if ARDUINO_USB_MODE
  cameraUsb.setTxBufferSize(4096);
#endif
  cameraUsb.begin(115200);
  initNightVisionLighting();
  pwmReady = initPwm();
  cameraStatus = initCamera();
  cameraReady = cameraStatus == ESP_OK;
  startAutomaticLighting();
}

void loop() {
  const int command = cameraUsb.read();
  if (command == 'C' || command == 'N') {
    sendPhoto(command == 'N');
  } else if (command == 'I') {
    startNightVisionLighting();
    manualIrOn = true;
    cameraUsb.println("CAMIR ON");
  } else if (command == 'O') {
    stopNightVisionLighting();
    manualIrOn = false;
    cameraUsb.println("CAMIR OFF");
  }
  if (autoMode && int32_t(millis() - nextUpdateAt) >= 0) {
    updateAutomaticLighting();
    nextUpdateAt = millis() + AUTO_INTERVAL_MS;
  }
  delay(1);
}
