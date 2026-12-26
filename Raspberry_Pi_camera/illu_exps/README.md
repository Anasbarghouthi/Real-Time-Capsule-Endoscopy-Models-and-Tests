# Four-LED ring bench guide

The Pi always captures the image and writes the PCA9685. Choose one experiment per session.
Every row uses the same 640 × 480 JPEG format, LED map, limits and CSV layout.

| Experiment | Decision runs on | PWM calculation | Programs to start |
| --- | --- | --- | --- |
| Ras_PC_AI | Laptop | Trained tiny PWM network | Laptop_code, then Respberry_code |
| Ras_PC | Laptop | Inverse brightness | Laptop_code, then Respberry_code |
| Ras_AI | Pi | Same trained network | Respberry_code only |
| Ras | Pi | Same inverse brightness rule | Respberry_code only |

## 1. Prepare the bench

Use a test target. This is bench software for four **active-high** LED driver inputs.
Disconnect power while wiring. Use a dedicated PCA9685 with no servos or other loads.
The software resets all 16 channels, then drives only the four selected channels.
Use current-limited LED drivers suitable for the LEDs and supply. PWM outputs are control
signals. Check LED current, heat dissipation and logic polarity before enabling the load.
Keep a physical power disconnect available.

| Raspberry Pi 40-pin header | PCA9685 |
| --- | --- |
| Pin 1, 3.3 V | VCC logic with 3.3 V pull-ups |
| Pin 3, GPIO2 | SDA |
| Pin 5, GPIO3 | SCL |
| Pin 6, ground | GND shared with the driver supply |

Use the six-pin logic header marked GND, OE, SCL, SDA, VCC, V+.
Leave V+ and the green power terminal disconnected for the logic check.
OE disables outputs when high. Leave it open only if the board has a pull-down.
For a dedicated board without a pull-down, tie OE to GND if no other source drives OE.
With load power off, connect CH0 through CH3 on the yellow PWM row to the four
3.3 V compatible driver control inputs. Use a common ground.

Keep the load supply separate from logic VCC. Do not put 5 V on the Pi I²C lines.
The defaults are bus 1, address 0x40 and nominal 1 kHz. See the
[Pi GPIO pinout](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html),
[breakout pin guide](https://learn.adafruit.com/16-channel-pwm-servo-driver/pinouts)
and [PCA9685 data sheet](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf).

## 2. Install on the Pi

Copy `illumination_pi.zip` from the laptop's `Raspberry_Pi_camera/illu_exps` into the Pi home folder.
Unpack it once. If you already have this folder, unpack to a new location to preserve existing sessions.
Use Raspberry Pi OS with Python 3.10 or newer. Keep `shared/` alongside all four experiments.

```bash
cd ~
sudo apt update
sudo apt install -y make unzip
unzip illumination_pi.zip
sudo raspi-config
```

Enable I2C under Interface Options, then reboot if asked.
See [Raspberry Pi configuration](https://www.raspberrypi.com/documentation/computers/configuration.html).
Run once for all four modes.

```bash
cd ~/illu_exps/Ras/Respberry_code
make setup
make pins
make check-pwm
make check
make dry SAVE=1
```

`pins` displays the expected wiring without accessing hardware. Bus 1 selects
GPIO2 and GPIO3 on the standard 40-pin header. No GPIO library is needed.
`check-pwm` reads MODE1 without writing PWM or starting the camera. A response
confirms communication only. Confirm the board and address physically.
`check` also lists cameras. If /dev/i2c-1 is missing, enable I2C and reboot first.
`dry` captures five frames without writing to the board. Use `make demo` to simulate
the input without a camera or I²C device.

## 3. Confirm the four positions

Start with a low current limit and a diffuse target. Run `make identify`.
Each LED pulses at 5% for 1.5 seconds. Match each channel to the area it
brightens **in the captured image**. The default is clockwise from upper left.

```text
          CH0       CH1
              camera
          CH3       CH2
```

The four sampling areas are 240 × 240 squares around the optical center.
If the LEDs sit at top, right, bottom and left, use `ANGLE=-90`.
The default is `ANGLE=-135`. Angles increase clockwise in image coordinates.
If the physical order differs, supply the four channel numbers in clockwise order.
For example, `make test CHANNELS=3,2,1,0 ANGLE=-90 MAX=15` maps top to CH3.
Repeat the options on each Pi command or edit the defaults in `shared/pi.mk`.
The laptop receives these settings automatically.

## 4. Run the first local test

```bash
cd ~/illu_exps/Ras/Respberry_code
make test MAX=15 SAVE=1
cd ~/illu_exps/Ras_AI/Respberry_code
make test MAX=15 SAVE=1
```

`test` enables the board for five images. `run` continues until Ctrl+C or
`COUNT` frames. For example, `make run MAX=15 COUNT=30 SAVE=1`.
A low cap may cause several channels to reach the same duty. Increase it only
after checking the hardware ratings and observed LED temperature. The default
ceiling is 60% to match the project's ESP32 sketch. It is a software limit,
not a rating for your LEDs.

## 5. Run either laptop mode

Use the same private Wi-Fi network. On Windows, open PowerShell inside
`Ras_PC_AI/Laptop_code` or `Ras_PC/Laptop_code`. Run `make setup` once to
install dependencies in the shared laptop environment if needed. Then run

```powershell
make check
ipconfig
make
```

Use the laptop Wi-Fi IPv4 address. Allow the receiver on the private network only.
The default TCP port is 5010. Set `PORT=5011` on both ends to change it.
Use `make IP=192.168.1.50` on the laptop to bind just that interface.
Use `make headless` for console only or `make SAVE=1` to save original JPEGs on the PC.

On the Pi, choose the matching folder and replace the example address.

```bash
cd ~/illu_exps/Ras_PC_AI/Respberry_code
make test IP=192.168.1.50 MAX=15 SAVE=1
```

Compare the displayed fingerprints. Type yes only when they match, then enter
the eight-digit code from the laptop. The PC receives the JPEG, computes four
duties and returns a numbered reply over TLS. The preview shows the four regions,
channel assignments, requested duty and mean grayscale Y. The Pi checks and applies
the reply. The PC display shows a command, not a measured electrical output.

Use `make run IP=192.168.1.50 MAX=15` for continuous capture. Press Q in the PC
preview or Ctrl+C on the Pi to stop. Start the laptop again for every new session.
To compare the rule, repeat on both ends in `Ras_PC`. For an offline trial
use `make demo IP=192.168.1.50` on the Pi after starting the matching PC listener.

## 6. Review the results

Each side creates a timestamped folder in `sessions/`. The CSV gives the
previous command, per-region brightness, new command, processing time and status
for each channel. JPEG saving is optional. Compare the **next frame** after a
command against the frame that produced it. Keep camera position, exposure,
duty cap, channel order, target and ambient light consistent across trials.
Watch for clipping, glare, dark corners and oscillation. A brightness improvement
does not guarantee sharper focus.

The capture loop targets one decision every 0.5 seconds. Change this with
`INTERVAL=0.3`. It lets exposure settle at up to 10% starting duty, then locks
exposure and analogue gain. Use `AUTO=1` to keep camera auto-exposure enabled.
Updates change each channel by at most five percentage points per frame.

The rule uses `MAX × (255 − mean grayscale) / 255`. The AI modes evaluate
the original tiny PWM model independently on each crop using an exported NumPy
copy of its weights and scaler. The original training target was a single image
duty. Regional use is experimental. Brightness warnings limit increases, invalid
crops move toward at most 10%, and low confidence holds the previous value.
A camera, decoding or communication failure ends the loop and requests full off.
Replies older than 2.5 seconds are rejected. A separate thread requests full off
after four seconds without an update. Stop the running process before using
`make off`. If the OS, process or I²C bus fails, the board can retain its last
settings. Disconnect LED power if necessary.

## Standalone lighting test images

The [test image collection](images_for_test/) contains 48 binary 640 × 480 PNG
patterns and 76 original JPEGs selected from the polyp_v4 training split.
The folders group images by visible lighting pattern. The experiment programs
do not load this collection automatically. Use it for research and teaching.
These images cannot serve as an independent detector test set.

The JPEG filenames retain their manifest IDs. Credit the original datasets
and follow each source's terms when reusing the images.

| Source | Images | Publication |
|---|---:|---|
| [PolypDB](https://github.com/DebeshJha/PolypDB) | 46 | [Jha et al., PolypDB](https://arxiv.org/abs/2409.00045) |
| [Kvasir](https://datasets.simula.no/kvasir/) | 14 | [Pogorelov et al., Kvasir](https://doi.org/10.1145/3083187.3083212) |
| [Kvasir-Capsule](https://datasets.simula.no/kvasir-capsule/) | 16 | [Smedsrud et al., Kvasir-Capsule](https://doi.org/10.1038/s41597-021-00920-z) |

## Developer checks on the laptop

From the full `illu_exps` folder, `make test` runs offline tests and `make package`
builds the Pi ZIP. Run `../../full_project/.venv/Scripts/python.exe -B tests/check_model.py`
to compare the exported weights with TorchScript. Regenerate the export only if
the source PWM model changes, using the same interpreter with `export_model.py`.
Keep the four Makefile folders and `shared` together. No YOLO weights are needed.
