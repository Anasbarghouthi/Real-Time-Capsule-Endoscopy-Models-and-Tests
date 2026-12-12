# BLE camera image test

This experiment transfers camera images from the DFR1154 to a computer over
Bluetooth Low Energy (BLE). The USB feature is in
`../USB_image_transfer/`.

## Files

- `firmware/ble_camera/ble_camera.ino` and `automatic_lighting.h`: BLE camera
  firmware and automatic regional illumination control.
- `receive_image.py`: computer-side BLE scanner and image receiver.
- `test_ble_transfer.py`: offline tests; no hardware required.
- `requirements.txt`: computer-side Python packages.
- `Makefile`: commands for scanning, capture, and offline tests.

## Setup

1. Enable Bluetooth on the computer. From this `BLE_image_transfer` folder, install
   the receiver packages if needed:

   ```powershell
   python -m pip install -r requirements.txt
   ```

2. In Arduino IDE, open `firmware/ble_camera/ble_camera.ino`. This sketch
   targets **Arduino ESP32 core 4.x**, including version 4.0.0 on this PC.
   Select **ESP32S3 Dev Module**, **Hardware CDC and JTAG**, **USB CDC On Boot
   Enabled**, **16MB Flash**, and **OPI PSRAM**.
3. Upload the sketch and leave the board powered. Uploading it replaces the
   firmware currently on the board. This version includes automatic regional
   illumination; re-upload the USB sketch to restore USB photo capture.

## Illumination

Connect the PCA9685 and external LEDs as described in the
[illumination wiring guide](../../illumination_control_system/README.md).
The camera starts the same 2 × 4 automatic PWM control at power-up. It uses
GPIO43/44 for I²C, PCA9685 address 0x40, and a 0–60% duty range. The onboard
infrared LEDs remain off. If the camera or PCA9685 is unavailable, check the
serial messages and wiring. Start hardware testing with one LED at low power.

The camera has one frame buffer. During a BLE image transfer the current PWM
values remain fixed; the updated firmware releases that buffer and updates
lighting before the next capture. A stalled transfer can delay lighting updates.

## Test and capture

From PowerShell in `BLE_image_transfer`:

```powershell
make                # Receive images until Ctrl+C
make help           # Show all commands
make test           # Offline protocol tests
make scan           # Look for CapsuleCamera over BLE
make photo          # Receive and save one image
```

If more than one matching camera appears, select an address printed by the scan:

```powershell
python receive_image.py --address YOUR_CAMERA_ADDRESS
make ADDRESS=YOUR_CAMERA_ADDRESS
```

The receiver saves a timestamped PNG under the configured Data folder:

```text
Data/images/project_files/ESP32-S3_camera_test/BLE_image_transfer/images/
```

The receiver requests numbered chunks and checks the complete frame's CRC32
before saving. The updated firmware can use larger chunks to reduce transfer
overhead; it must be uploaded before this speedup is available. The receiver
also supports the older 16-byte protocol and falls back if long BLE reads are
not supported. Failed or incomplete transfers are not saved as images.
This first test uses a small 160 × 120 RGB565 frame. BLE may be slow; this is
not video streaming. Continuous mode keeps the connection open and targets up
to 2 images per second. The terminal reports the measured rate. BLE throughput,
camera capture and PNG saving may make the actual rate lower. Upload the latest
firmware for illumination updates between captures. Temporary connection and
transfer errors are retried.

This initial test uses an open, unencrypted BLE service. Connect only one
computer at a time; simultaneous clients are not coordinated. Use
non-sensitive test images in a controlled environment.
The sketch does not implement the USB photo protocol or infrared controls.

## Troubleshooting

- If scanning fails, enable Bluetooth and check the computer's permissions.
- If no camera appears, check that the BLE sketch is uploaded, the board has
  power, and the computer is in range. Its advertised name is `CapsuleCamera`.
- Arduino Serial Monitor at 115200 baud shows initial camera and BLE status.
  The receiver reports timeouts, invalid frames, and checksum errors.
- Offline tests verify computer-side protocol logic. BLE transfer and lighting
  together still need a physical test with the flashed board and PCA9685.

References: [Arduino ESP32 BLE documentation](https://docs.espressif.com/projects/arduino-esp32/en/latest/libraries/ble.html)
and [Bleak client documentation](https://bleak.readthedocs.io/en/stable/api/client.html).
