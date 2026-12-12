#include <Arduino.h>
#include <BLE.h>
#include <esp_camera.h>

// Initial single-client test for DFRobot DFR1154, Arduino ESP32 core 4.x.
// RGB565, 160x120 keeps the BLE test small. This is not a video stream.
static const BLEUUID SERVICE("6c7b1000-4c39-4c5a-a80a-417d9770b2a1");
static const BLEUUID CONTROL("6c7b1001-4c39-4c5a-a80a-417d9770b2a1");
static const BLEUUID STATUS("6c7b1002-4c39-4c5a-a80a-417d9770b2a1");
static const BLEUUID DATA("6c7b1003-4c39-4c5a-a80a-417d9770b2a1");
BLECharacteristic statusChar, dataChar;
camera_fb_t *frame = nullptr;
esp_err_t cameraStatus = ESP_FAIL;
portMUX_TYPE guard = portMUX_INITIALIZER_UNLOCKED;
volatile bool connected = false;
volatile bool captureRequested = false;
volatile bool transferReady = false;
volatile bool chunkRequested = false;
volatile uint32_t requestedOffset = 0;
volatile uint16_t requestedLength = 16;
constexpr size_t FAST_CHUNK_SIZE = 244;

void put16(uint8_t *p, uint16_t v) { p[0] = v; p[1] = v >> 8; }
void put32(uint8_t *p, uint32_t v) {
  p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24;
}
uint32_t crc32(const uint8_t *data, size_t length) {
  uint32_t crc = 0xffffffff;
  for (size_t i = 0; i < length; ++i) {
    crc ^= data[i];
    for (int bit = 0; bit < 8; ++bit)
      crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
  }
  return crc ^ 0xffffffff;
}
void setStatus(uint8_t state, uint16_t width = 0, uint16_t height = 0,
               uint32_t length = 0, uint32_t checksum = 0) {
  uint8_t data[14] = {};
  data[0] = state;
  data[1] = state == 2 ? 2 : 0; // 2 = RGB565 with large-chunk support
  put16(data + 2, width); put16(data + 4, height);
  put32(data + 6, length); put32(data + 10, checksum);
  statusChar.setValue(data, sizeof(data));
}
esp_err_t initCamera() {
  camera_config_t c = {};
  c.pin_pwdn = -1; c.pin_reset = -1; c.pin_xclk = 5;
  c.pin_sccb_sda = 8; c.pin_sccb_scl = 9;
  c.pin_d0 = 16; c.pin_d1 = 18; c.pin_d2 = 21; c.pin_d3 = 17;
  c.pin_d4 = 14; c.pin_d5 = 7; c.pin_d6 = 6; c.pin_d7 = 4;
  c.pin_vsync = 1; c.pin_href = 2; c.pin_pclk = 15;
  c.xclk_freq_hz = 20000000; c.ledc_timer = LEDC_TIMER_0;
  c.ledc_channel = LEDC_CHANNEL_0; c.pixel_format = PIXFORMAT_RGB565;
  c.frame_size = FRAMESIZE_QQVGA; c.fb_count = 1;
  c.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  c.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
  return esp_camera_init(&c);
}
#include "automatic_lighting.h"

void setup() {
  Serial.begin(115200);
  pinMode(IR_ENABLE_PIN, OUTPUT);
  digitalWrite(IR_ENABLE_PIN, LOW);
  pwmReady = initPwm();
  cameraStatus = initCamera();
  cameraReady = cameraStatus == ESP_OK;
  startAutomaticLighting();
  if (!BLE.begin("CapsuleCamera")) { Serial.println("BLE initialization failed"); return; }
  BLEServer server = BLE.createServer();
  if (!server) { Serial.println("BLE server creation failed"); return; }
  server.onConnect([](BLEServer, const BLEConnInfo &) {
    portENTER_CRITICAL(&guard); connected = true; portEXIT_CRITICAL(&guard);
  });
  server.onDisconnect([](BLEServer s, const BLEConnInfo &, uint8_t) {
    portENTER_CRITICAL(&guard);
    connected = false; transferReady = false; captureRequested = false; chunkRequested = false;
    portEXIT_CRITICAL(&guard);
    s.startAdvertising();
  });
  BLEService service = server.createService(SERVICE);
  if (!service) { Serial.println("BLE service creation failed"); return; }
  BLECharacteristic control = service.createCharacteristic(CONTROL, BLEProperty::Write, BLEPermission::WriteOpen);
  statusChar = service.createCharacteristic(STATUS, BLEProperty::Read, BLEPermission::ReadOpen);
  dataChar = service.createCharacteristic(DATA, BLEProperty::Read, BLEPermission::ReadOpen);
  if (!control || !statusChar || !dataChar) { Serial.println("BLE characteristic creation failed"); return; }
  setStatus(0);
  const uint8_t empty[4] = {255,255,255,255};
  dataChar.setValue(empty, sizeof(empty));
  control.onWrite([](BLECharacteristic c, const BLEConnInfo &) {
    size_t length = 0;
    const uint8_t *value = c.getValue(&length);
    if (!value) return;
    if (length == 1 && value[0] == 'C') {
      bool accept = false;
      portENTER_CRITICAL(&guard);
      if (connected && !captureRequested) {
        transferReady = false; chunkRequested = false; accept = true;
      }
      portEXIT_CRITICAL(&guard);
      if (accept) {
        setStatus(1);
        portENTER_CRITICAL(&guard);
        if (connected) captureRequested = true;
        portEXIT_CRITICAL(&guard);
      }
    } else if (length == 5 && (value[0] == 'R' || value[0] == 'L')) {
      const uint32_t offset = uint32_t(value[1]) | (uint32_t(value[2]) << 8) |
                              (uint32_t(value[3]) << 16) | (uint32_t(value[4]) << 24);
      const uint8_t empty[4] = {255,255,255,255};
      dataChar.setValue(empty, sizeof(empty));
      portENTER_CRITICAL(&guard);
      if (connected && transferReady) {
        requestedOffset = offset;
        requestedLength = value[0] == 'L' ? FAST_CHUNK_SIZE : 16;
        chunkRequested = true;
      }
      portEXIT_CRITICAL(&guard);
    }
  });
  if (!server.start()) { Serial.println("BLE server start failed"); return; }
  BLEAdvertising advertising = BLE.getAdvertising();
  advertising.addServiceUUID(SERVICE);
  if (!advertising.start()) { Serial.println("BLE advertising failed"); return; }
  Serial.printf("CapsuleCamera BLE ready; camera status: %d\n", int(cameraStatus));
}
void loop() {
  bool isConnected, capture, chunk;
  uint32_t offset;
  uint16_t chunkLength;
  portENTER_CRITICAL(&guard);
  isConnected = connected;
  capture = captureRequested;
  chunk = chunkRequested;
  offset = requestedOffset;
  chunkLength = requestedLength;
  chunkRequested = false;
  portEXIT_CRITICAL(&guard);
  if (!isConnected) {
    if (frame) { esp_camera_fb_return(frame); frame = nullptr; }
    capture = false;
    chunk = false;
  }
  if (capture) {
    if (frame) { esp_camera_fb_return(frame); frame = nullptr; }
    // Release the previous transfer frame and update lighting before the next
    // capture, even when the BLE client stays connected continuously.
    if (autoMode && int32_t(millis() - nextUpdateAt) >= 0) {
      updateAutomaticLighting();
      nextUpdateAt = millis() + AUTO_INTERVAL_MS;
    }
    frame = takeFreshFrame();
    if (!frame || !frame->buf || frame->format != PIXFORMAT_RGB565 ||
        frame->len != frame->width * frame->height * 2) {
      if (frame) { esp_camera_fb_return(frame); frame = nullptr; }
      setStatus(3);
    } else {
      uint32_t checksum = crc32(frame->buf, frame->len);
      portENTER_CRITICAL(&guard); transferReady = connected; portEXIT_CRITICAL(&guard);
      setStatus(2, frame->width, frame->height, frame->len, checksum);
    }
    portENTER_CRITICAL(&guard); captureRequested = false; portEXIT_CRITICAL(&guard);
  } else if (chunk && frame && offset < frame->len) {
    uint8_t packet[FAST_CHUNK_SIZE + 4];
    put32(packet, offset);
    size_t length = min(size_t(chunkLength), frame->len - size_t(offset));
    memcpy(packet + 4, frame->buf + offset, length);
    dataChar.setValue(packet, length + 4);
  }
  // A BLE transfer retains the only camera buffer until disconnect. Resume
  // feedback when it is released, including when no BLE client is connected.
  if (!frame && autoMode && int32_t(millis() - nextUpdateAt) >= 0) {
    updateAutomaticLighting();
    nextUpdateAt = millis() + AUTO_INTERVAL_MS;
  }
  delay(1);
}
