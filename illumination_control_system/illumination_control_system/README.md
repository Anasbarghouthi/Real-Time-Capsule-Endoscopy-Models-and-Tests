# Illumination control system

`illumination_control_system.ino` is the complete Arduino sketch for the DFRobot DFR1154 and PCA9685 breakout. The ESP32 calculates the external white LED duty cycles from each camera frame and sends them to the PCA9685 over I²C. It runs on its own after power-up and uses the camera library and Wire included in the Espressif Arduino core.

## Wiring

| DFR1154 | PCA9685 module |
| --- | --- |
| GPIO43 | SDA |
| GPIO44 | SCL |
| GND | GND |
| Regulated 3.3 V | VCC (logic) |

The Gravity connector's `+` supplies 3.3 V on DFR1154 V1.1. On V1.0, that contact is a power input and the PCA9685 logic needs its own regulated 3.3 V supply. Use 3.3 V I²C pull-ups. The breakout's `V+` is a separate load supply.

Use an active-high, 3.3 V-compatible MOSFET or LED driver per white LED, with current limiting sized for that LED and its supply. Share the LED supply ground with the PCA9685 and ESP32. The PCA9685 outputs supply control signals to these drivers. Start with one LED and verify wiring and polarity at a low duty cycle. The sketch assumes address `0x40` with the address jumpers at their defaults.

Board references: [DFR1154 pinout](https://wiki.dfrobot.com/dfr1154/#pinout), [RoboticX breakout](https://roboticx.ps/product/3811/), [PCA9685 datasheet](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf).

## Upload and test

Open `illumination_control_system.ino` in Arduino IDE. Use **ESP32S3 Dev Module**, **Hardware CDC and JTAG**, **16MB Flash**, and **OPI PSRAM**. Upload using the camera's USB-C data cable.

After the camera and PCA9685 initialize, the LEDs start at **10%** while the camera settles. The ESP32 then reads each region and updates its LED. No commands or laptop are needed after upload when both boards have power. To check readiness and the current duty cycles, you can optionally send `status` in Serial Monitor at **115200** with **New Line** selected. If the camera or PCA9685 cannot initialize, check the connections and reset the board. If the camera later stops returning valid frames, the LEDs turn off after three failed attempts and the ESP32 keeps checking for valid frames.

Serial Monitor reports the last successfully written duty cycles for **CH0–CH15 every five seconds** while it is open. Unused channels show 0%. Reports may be delayed during a photo transfer or a slow capture. The report is read-only. Automatic brightness control runs even when Serial Monitor is closed.

The default image grid is **2 rows × 4 columns**. LEDs 1–4 correspond to the top row and LEDs 5–8 to the bottom row, both from left to right as viewed in the captured photo. LED numbers start at 1, so LED 1 uses PCA9685 channel 0. For four LEDs, change `REGION_COLUMNS` to 2 and upload again. Each LED can affect more than one image region.

The sketch uses the inverse-brightness rule from [pwm_duty_prediction.py](../PWM%20without%20AI/Image_Processing/pwm_duty_prediction.py) and the integer RGB-to-grayscale conversion from [main.py](../PWM%20without%20AI/Image_Processing/main.py). The target duty is `min + (255 - mean grayscale) × (max - min) / 255`. Mean grayscale drives the duty calculation. The Python script's dark-pixel threshold is a separate reporting statistic. The sketch starts with a 0–60% target range and gradually moves each LED toward its target. Camera exposure and gain remain automatic.

## Save a photo with the chosen illumination

Close Serial Monitor and run the existing receiver from the workspace root:

```powershell
python .\ESP32-S3_camera_test\USB_image_transfer\capture_images.py --port COM5 --count 1
```

Use the port shown in Arduino IDE. The receiver saves the photo under the configured Data folder at `Data/images/project_files/ESP32-S3_camera_test/images/`. The built-in infrared LEDs stay off with this sketch. The normal USB capture command works while the external LED settings are active.
