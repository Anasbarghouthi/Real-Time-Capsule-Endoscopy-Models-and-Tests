#include <Arduino.h>
#include <Wire.h>
#include <esp_camera.h>
#include <sdkconfig.h>
#include <stdio.h>
#include <string.h>

// All GPIO43/44 traffic is I2C. Native USB is for diagnostics and photos.
#if ARDUINO_USB_CDC_ON_BOOT
auto &usb = Serial;
#elif ARDUINO_USB_MODE
#include <HWCDC.h>
HWCDC usb;
#else
#error Select Hardware CDC and JTAG under Tools > USB Mode.
#endif

// Reserve the I2C peripheral used by the camera driver for SCCB.
#if CONFIG_SCCB_HARDWARE_I2C_PORT1
TwoWire &pwmBus = Wire;
#else
TwoWire &pwmBus = Wire1;
#endif

constexpr int PWM_SDA = 43;
constexpr int PWM_SCL = 44;
constexpr uint8_t PCA_ADDRESS = 0x40;
constexpr uint32_t PWM_FREQUENCY_HZ = 1000;
constexpr int IR_ENABLE_PIN = 47;

constexpr unsigned REGION_ROWS = 2;
constexpr unsigned REGION_COLUMNS = 4;  // Change to 2 for four LEDs.
constexpr unsigned LED_COUNT = REGION_ROWS * REGION_COLUMNS;
constexpr unsigned PCA_CHANNEL_COUNT = 16;
static_assert(LED_COUNT > 0 && LED_COUNT <= PCA_CHANNEL_COUNT, "Use 1 to 16 regions.");

constexpr framesize_t FRAME_SIZE = FRAMESIZE_QVGA;
constexpr unsigned AUTO_MIN_DUTY = 0;
constexpr unsigned AUTO_MAX_DUTY = 60;
constexpr unsigned AUTO_START_DUTY = 10;
constexpr uint32_t AUTO_INTERVAL_MS = 300;
constexpr uint32_t DUTY_REPORT_INTERVAL_MS = 5000;
constexpr unsigned FRAME_FAILURE_LIMIT = 3;
static_assert(AUTO_MIN_DUTY <= AUTO_START_DUTY && AUTO_START_DUTY <= AUTO_MAX_DUTY &&
              AUTO_MAX_DUTY <= 100, "Check the automatic duty limits.");

constexpr unsigned PWM_COUNTS = 4096;
constexpr uint8_t PCA_MODE1 = 0x00;
constexpr uint8_t PCA_MODE2 = 0x01;
constexpr uint8_t PCA_LED0_ON_L = 0x06;
constexpr uint8_t PCA_PRESCALE = 0xFE;
constexpr uint8_t PCA_AUTO_INCREMENT = 0x20;
constexpr uint8_t PCA_SLEEP = 0x10;

bool pwmReady = false;
bool cameraReady = false;
bool autoMode = false;
unsigned dutyPercent[PCA_CHANNEL_COUNT] = {};
unsigned consecutiveFrameFailures = 0;
uint32_t nextUpdateAt = 0;
uint32_t lastDutyReportAt = 0;

bool writePca(uint8_t address, const uint8_t *bytes, size_t length) {
  pwmBus.beginTransmission(PCA_ADDRESS);
  pwmBus.write(address);
  pwmBus.write(bytes, length);
  return pwmBus.endTransmission() == 0;
}

bool writePcaRegister(uint8_t address, uint8_t value) {
  return writePca(address, &value, 1);
}

bool writeDuty(unsigned channel, unsigned percent) {
  unsigned ticks = (percent * PWM_COUNTS + 50) / 100;
  uint8_t values[] = {0, 0, uint8_t(ticks & 0xff), uint8_t(ticks >> 8)};
  if (percent == 0) {
    values[3] = 0x10;  // PCA9685 full OFF bit.
  } else if (percent == 100) {
    values[1] = 0x10;  // PCA9685 full ON bit.
    values[3] = 0;
  }
  if (!writePca(PCA_LED0_ON_L + 4 * channel, values, sizeof(values))) {
    return false;
  }
  dutyPercent[channel] = percent;
  return true;
}

bool turnAllOff() {
  bool success = true;
  for (unsigned channel = 0; channel < PCA_CHANNEL_COUNT; ++channel) {
    if (!writeDuty(channel, 0)) {
      success = false;
    }
  }
  return success;
}

bool initPwm() {
  if (!pwmBus.begin(PWM_SDA, PWM_SCL, 100000)) {
    return false;
  }
  const uint32_t divider = PWM_COUNTS * PWM_FREQUENCY_HZ;
  const uint32_t prescale = (25000000UL + divider / 2) / divider - 1;
  constexpr uint8_t NON_INVERTED_PUSH_PULL = 0x04;
  if (prescale < 3 || prescale > 255 ||
      !writePcaRegister(PCA_MODE1, PCA_AUTO_INCREMENT | PCA_SLEEP) ||
      !writePcaRegister(PCA_MODE2, NON_INVERTED_PUSH_PULL) ||
      !writePcaRegister(PCA_PRESCALE, uint8_t(prescale)) ||
      !turnAllOff() ||
      !writePcaRegister(PCA_MODE1, PCA_AUTO_INCREMENT)) {
    return false;
  }
  delay(1);  // Allow the PCA9685 oscillator to start.
  return true;
}

bool initCamera() {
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
  config.pixel_format = PIXFORMAT_RGB565;
  config.frame_size = psramFound() ? FRAME_SIZE : FRAMESIZE_QVGA;
  config.fb_count = 1;
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  config.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
  const esp_err_t error = esp_camera_init(&config);
  if (error != ESP_OK) {
    usb.printf("Camera initialization failed (0x%x).\n", unsigned(error));
  }
  return error == ESP_OK;
}

camera_fb_t *takeFreshFrame() {
  if (!cameraReady) {
    return nullptr;
  }
  // Discard a queued frame that may have been captured before the last duty update.
  camera_fb_t *frame = esp_camera_fb_get();
  if (frame != nullptr) {
    esp_camera_fb_return(frame);
    frame = esp_camera_fb_get();
  }
  if (frame != nullptr && (frame->buf == nullptr || frame->format != PIXFORMAT_RGB565 ||
      frame->width < REGION_COLUMNS || frame->height < REGION_ROWS ||
      frame->len != frame->width * frame->height * 2)) {
    esp_camera_fb_return(frame);
    return nullptr;
  }
  return frame;
}

unsigned grayscale(const uint8_t *pixel) {
  // The camera sends RGB565 with the high byte first.
  const unsigned red5 = pixel[0] >> 3;
  const unsigned green6 = ((pixel[0] & 7) << 3) | (pixel[1] >> 5);
  const unsigned blue5 = pixel[1] & 31;
  const unsigned red = (red5 << 3) | (red5 >> 2);
  const unsigned green = (green6 << 2) | (green6 >> 4);
  const unsigned blue = (blue5 << 3) | (blue5 >> 2);
  return (77 * red + 150 * green + 29 * blue) >> 8;
}

size_t regionBoundary(size_t pixels, size_t divisions, size_t index) {
  // Match NumPy array_split. Give the first regions any extra pixels.
  return index * (pixels / divisions) + min(index, pixels % divisions);
}

void calculateTargetDuties(const camera_fb_t &frame, unsigned targets[]) {
  for (unsigned row = 0; row < REGION_ROWS; ++row) {
    const size_t yBegin = regionBoundary(frame.height, REGION_ROWS, row);
    const size_t yEnd = regionBoundary(frame.height, REGION_ROWS, row + 1);
    for (unsigned column = 0; column < REGION_COLUMNS; ++column) {
      const size_t xBegin = regionBoundary(frame.width, REGION_COLUMNS, column);
      const size_t xEnd = regionBoundary(frame.width, REGION_COLUMNS, column + 1);
      uint32_t sum = 0;
      for (size_t y = yBegin; y < yEnd; ++y) {
        for (size_t x = xBegin; x < xEnd; ++x) {
          sum += grayscale(frame.buf + 2 * (y * frame.width + x));
        }
      }
      // Equivalent to (255 - mean brightness) / 255 without rounding the mean first.
      const uint64_t fullBrightness = uint64_t(255) * (yEnd - yBegin) * (xEnd - xBegin);
      const uint64_t darkness = fullBrightness - sum;
      targets[row * REGION_COLUMNS + column] =
          AUTO_MIN_DUTY + (darkness * (AUTO_MAX_DUTY - AUTO_MIN_DUTY) + fullBrightness / 2)
                          / fullBrightness;
    }
  }
}

void reportPwmFailure() {
  autoMode = false;
  pwmReady = false;
  usb.println("PCA9685 write failed. Disconnect LED power if the outputs stay on.");
}

void startAutomaticLighting() {
  if (!pwmReady || !cameraReady) {
    usb.println("Automatic PWM could not start. Check camera and PCA9685 wiring.");
    return;
  }
  for (unsigned channel = 0; channel < LED_COUNT; ++channel) {
    if (!writeDuty(channel, AUTO_START_DUTY)) {
      turnAllOff();
      reportPwmFailure();
      return;
    }
  }
  autoMode = true;
  nextUpdateAt = millis() + AUTO_INTERVAL_MS;
  usb.println("Automatic regional PWM enabled.");
}

void updateAutomaticLighting() {
  camera_fb_t *frame = takeFreshFrame();
  if (frame == nullptr) {
    if (consecutiveFrameFailures < FRAME_FAILURE_LIMIT &&
        ++consecutiveFrameFailures == FRAME_FAILURE_LIMIT) {
      usb.println("No valid frames. Turning LEDs off while waiting for the camera.");
      if (!turnAllOff()) {
        reportPwmFailure();
      }
    }
    return;
  }
  consecutiveFrameFailures = 0;

  unsigned targets[LED_COUNT];
  calculateTargetDuties(*frame, targets);
  esp_camera_fb_return(frame);
  for (unsigned channel = 0; channel < LED_COUNT; ++channel) {
    const int change = int(targets[channel]) - int(dutyPercent[channel]);
    if (change == 0) {
      continue;
    }
    const int step = max(1, abs(change) / 4);
    const unsigned duty = int(dutyPercent[channel]) + (change > 0 ? step : -step);
    if (!writeDuty(channel, duty)) {
      reportPwmFailure();
      return;
    }
  }
}

void sendPhoto() {
  camera_fb_t *frame = takeFreshFrame();
  if (frame == nullptr) {
    usb.println("CAMERR Camera did not produce a valid RGB565 frame.");
    return;
  }
  usb.printf("CAMRGB565_BLOCK %u %u %u\n", unsigned(frame->width),
             unsigned(frame->height), unsigned(frame->len));
  size_t sent = 0;
  while (sent < frame->len) {
    const uint32_t waitingSince = millis();
    while (usb.read() != 'B' && millis() - waitingSince < 2500) {
      delay(1);
    }
    if (millis() - waitingSince >= 2500) {
      break;
    }
    const size_t blockEnd = min(sent + size_t(1024), frame->len);
    const uint32_t sendingSince = millis();
    while (sent < blockEnd && millis() - sendingSince < 2500) {
      const size_t written = usb.write(frame->buf + sent, min(size_t(256), blockEnd - sent));
      sent += written;
      if (written == 0) {
        delay(1);
      }
    }
    if (sent != blockEnd) {
      break;
    }
  }
  esp_camera_fb_return(frame);
}

void printDutyCycles() {
  if (!usb) {
    return;
  }
  if (!pwmReady) {
    usb.println("PWM duty cycles unavailable: PCA9685 is not ready.");
    return;
  }

  char report[256] = "PWM duty";
  size_t length = strlen(report);
  for (unsigned ch = 0; ch < PCA_CHANNEL_COUNT; ++ch) {
    const size_t remaining = sizeof(report) - length;
    const int written = snprintf(report + length, remaining, " | CH%u: %u%%", ch, dutyPercent[ch]);
    if (written < 0 || size_t(written) >= remaining) {
      return;
    }
    length += written;
  }
  report[length++] = '\n';
  // Skip this report if the PC is not reading fast enough.
  if (usb.availableForWrite() >= int(length)) {
    usb.write(reinterpret_cast<const uint8_t *>(report), length);
  }
}

void printDutyCyclesIfDue(uint32_t now) {
  if (now - lastDutyReportAt >= DUTY_REPORT_INTERVAL_MS) {
    lastDutyReportAt = now;
    printDutyCycles();
  }
}

void runDiagnostic(const char *command) {
  if (strcmp(command, "status") == 0) {
    usb.printf("Camera %s | PCA9685 %s | %s mode\n",
               cameraReady ? "ready" : "unavailable", pwmReady ? "ready" : "unavailable",
               autoMode ? "automatic" : "stopped");
    printDutyCycles();
  } else {
    usb.println("PWM is automatic. Type status to read the current duty cycles.");
  }
}

void setup() {
#if ARDUINO_USB_MODE
  usb.setTxBufferSize(4096);
#endif
  usb.begin(115200);
  pinMode(IR_ENABLE_PIN, OUTPUT);
  digitalWrite(IR_ENABLE_PIN, LOW);
  pwmReady = initPwm();
  cameraReady = initCamera();
  startAutomaticLighting();
  lastDutyReportAt = millis();
}

void loop() {
  static char line[48];
  static size_t length = 0;
  static bool overflow = false;
  while (usb.available()) {
    const int ch = usb.read();
    if (ch == 'C' && length == 0 && !overflow) {
      sendPhoto();  // Existing capture_images.py request.
    } else if (ch == '\n' || ch == '\r') {
      if (length && !overflow) {
        line[length] = '\0';
        runDiagnostic(line);
      }
      length = 0;
      overflow = false;
    } else if (ch >= 32 && ch <= 126) {
      if (length < sizeof(line) - 1) {
        line[length++] = char(ch);
      } else {
        overflow = true;
      }
    }
  }
  if (autoMode && int32_t(millis() - nextUpdateAt) >= 0) {
    updateAutomaticLighting();
    nextUpdateAt = millis() + AUTO_INTERVAL_MS;
  }
  // This runs between photos, so status text cannot interrupt a binary frame.
  printDutyCyclesIfDue(millis());
  delay(1);
}
