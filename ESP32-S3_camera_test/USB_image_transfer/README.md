# USB camera image transfer

Capture normal and infrared photos from the DFR1154 camera over USB. This
feature contains its firmware, computer-side programs, and offline tests.

## Files

- `firmware/camera_usb_capture/camera_usb_capture.ino`: camera firmware.
  Keep `automatic_lighting.h` and the infrared `.cpp` and `.h` files with it.
- `capture_images.py`: normal capture and shared USB receiver.
- `capture_night_vision_images.py`: capture with infrared lighting.
- `control_infrared_leds.py` and `disable_night_vision.py`: manual LED control.
- `test_usb_transfer.py`: offline protocol tests; no camera required.
- `requirements.txt`: Python packages for this feature.
- `Makefile`: commands for USB capture and testing.

## Setup and commands

Connect a USB-C data cable and upload the sketch using Arduino IDE. Select
**ESP32S3 Dev Module**, **Hardware CDC and JTAG**, **16MB Flash**,
**Flash Mode: QIO 80MHz**, and **PSRAM: OPI PSRAM**. These are separate
settings. Uploading replaces the firmware currently on the board. Close
Arduino Serial Monitor before running the PC commands.

Open PowerShell in this `USB_image_transfer` folder:

```powershell
python -m pip install -r requirements.txt
make test
make ports
make stream PORT=COM5
make photo PORT=COM5
make night PORT=COM5
make ir-on PORT=COM5
make ir-off PORT=COM5
```

Replace `COM5` with the camera's port. Add `COUNT=3` to a capture command
for three photos. Manual infrared lighting remains on until switched off or
the board is reset.

`make stream PORT=COM5` saves images continuously until Ctrl+C, targeting 2 fps.
It displays the measured rate and requires at least 640 × 480 rather than silently
accepting the camera's lower-resolution fallback. The actual rate depends on
the sensor, USB transfer, encoding, illumination control and storage; 2 fps is
a target, not a guarantee. The updated sketch requires PSRAM, captures 640 ×
480 RGB565 and includes the PCA9685 automatic illumination controller. The
computer converts the raw color frames to high-quality JPEG (quality 90, no
chroma subsampling). It also supports the onboard IR LED commands. Upload the
updated sketch with OPI PSRAM enabled before using this mode. See the
[illumination wiring guide](../../illumination_control_system/README.md).

Photos are saved as timestamped JPEGs under
`Data/images/project_files/ESP32-S3_camera_test/images/`. The project root's
`data_paths.json` controls the Data location.

Each saved image has a row in `Data/images/project_files/ESP32-S3_camera_test/illumination_duty.csv`,
next to the `images` folder. It records the received time, image name, IR state,
controller status and PCA9685 channel 0–15 duty percentages. These are the last
successfully commanded values during capture, not measurements of LED current.
Upload the updated USB sketch to report them. Older firmware records
`not_reported` with blank duty fields; an unavailable controller is recorded as
`unavailable` with blank duty fields.

See the [detailed USB setup guide](../../Doc/ESP32_camera_reference/USB_Setup.txt)
for board settings and troubleshooting.
