# Raspberry Pi camera over Wi-Fi

Connect the Pi and Windows laptop to the same private Wi-Fi network. The Pi
sends JPEGs directly to the laptop using a paired TLS connection over TCP.
Use the updated programs on both devices. Keep `Laptop_code` under
`Raspberry_Pi_camera/comm_exps/WIFI` in this project
so it can load the selected model in place. Copy only `Respberry_code` to the Pi.
Use Python 3.10 or newer.

## Quick start with GNU Make

1. **Laptop** — Open PowerShell in `Laptop_code` and run `make`. The first run
   creates the viewer environment if needed. Choose the laptop's Wi-Fi IPv4
   address, leave **Model** on **V2.09** or select **V1**, then click
   **Start receiver** and wait for the pairing code.
2. **Pi** — Open a terminal in `Respberry_code`. If Make is missing, install it
   with `sudo apt install make`. Run `make setup` once if Picamera2 is missing.
3. Run `make test` on the Pi for five photos or `make` for continuous capture.
   Enter the laptop address when prompted. Compare the fingerprints, then
   enter the pairing code if they match. Use Ctrl+C to stop capture.

| Folder | Command | Purpose |
| --- | --- | --- |
| Either | `make help` | Show available commands |
| Laptop | `make` | Open the receiver with V2.09 selected |
| Laptop | `make MODEL=V1` | Open the receiver with the original V1 selected |
| Laptop | `make ip` | Find the laptop's Wi-Fi IPv4 address |
| Laptop | `make test-model` | Test the viewer, Wi-Fi protocol and project model locally |
| Pi | `make check` | Check the camera installation |
| Pi | `make IP=192.168.1.50 FPS=2` | Start continuous capture using the specified address |
| Pi | `make image FILE=/home/pi/test.jpg` | Send one existing JPEG |

Replace the sample IP with the laptop's Wi-Fi address. If you changed the
receiver port, add `PORT=5002` or the chosen port to the Pi command.
The following sections explain the control loop and manual Python commands.

## Automatic capture rate

The laptop runs the selected Wi-Fi YOLO polyp detector on each new JPEG.
The viewer draws boxes on the preview and shows the highest confidence and
the rate command for that image. The original file stays unchanged.

| Model output | Command to the Pi |
| --- | --- |
| No recent detections | Use the base rate from `--fps`, normally 2 fps |
| Detection at the app's 25% confidence threshold | Request 10 fps |
| Another detection | Extend the boost for another three seconds |
| First unflagged frame at least three seconds after the last detection | Return to the base rate |

The Pi enforces a maximum target of 10 fps and reports any lower sensor
limit. The measured receive rate also depends on inference, Wi-Fi and storage.
The laptop sends the command in the encrypted save acknowledgement. Retrying
an already saved frame cannot prolong a boost. A model failure stops the
receiver and shows an error. The last saved JPEG remains available.

V2.09 is the brightness trial fine-tuned on polyp_v4. A flagged region is
a research prediction for a possible polyp and cannot establish cancer.
See the [project's model description](../../../full_project/README.md).

## 1. Start the laptop first

Open PowerShell in `Laptop_code`. Install the dependencies once and launch the viewer.
The receiver starts a local worker using the existing `full_project/.venv`.
V2.09 uses the saved `polyp_yolo26s_v2_s09_brightness` weights from the shared
Data directory. V1 uses the original project checkpoint. The worker checks
the selected file against its recorded hash. The web app keeps its own settings.
To switch, stop the Pi sender, click **Stop receiver**, change **Model**,
start the receiver again and reconnect the sender using the new pairing code.
The Python launcher also accepts `--model V1` or `--model V2.09`.
The worker uses the project's model loader, chooses GPU when available and
runs at image size 640. The web app can stay closed.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ipconfig
.\.venv\Scripts\python.exe laptop_receiver.py
```

1. Find the **IPv4 Address** under the active Wi-Fi adapter in `ipconfig`.
   Select or type that address in the viewer. Leave the port at **5001**.
2. Choose where to save the images, then click **Start receiver**.
   Wait for the model to load and the eight-digit pairing code to appear.
   If prompted by Windows Firewall, allow Python on your private network only.
3. Keep the viewer open. **Copy Pi command** copies a five-image test
   command with the selected address and port. Paste it into a Pi terminal
   or type the equivalent command below.

## 2. Send the first five images

Copy just `Respberry_code` to your Pi. Open its directory in a terminal.
On Raspberry Pi OS with a CSI camera connected, run these setup commands once.

```bash
sudo apt update
sudo apt install -y python3-picamera2
rpicam-hello --list-cameras
```

Replace `192.168.1.50` with the laptop's Wi-Fi address.

```bash
python3 pi_sender.py 192.168.1.50 --count 5
```

Compare the five groups of characters printed on the Pi with the laptop
fingerprint. If they match, type the laptop's eight-digit code on the Pi and
press Enter. The digits stay hidden as you type. If the fingerprints differ,
press Ctrl+C and recheck the address. Pair within 90 seconds.

The first capture follows a two-second camera warmup. The laptop should show
**5 images saved** for a fresh session, with a preview of the last photo.
The Pi prints a confirmation after each successful save. When sending ends,
the laptop returns to **Waiting for Pi** and keeps the preview.

## 3. Run the experiment

From the Pi, choose one command. Each new sender process asks you to pair.
Press Ctrl+C to stop the sender, then click **Stop receiver** on the laptop.

```bash
# Continuous capture with a 2 fps base, 640 × 480 and JPEG quality 85
python3 pi_sender.py 192.168.1.50

# One hundred photographs with a 5 fps base and automatic boost to 10 fps
python3 pi_sender.py 192.168.1.50 --fps 5 --width 1280 --height 720 --quality 85 --count 100

# Send one JPEG already on the Pi, without opening the camera
python3 pi_sender.py 192.168.1.50 --image /home/pi/test.jpg
```

## What gets saved

- The laptop stores the original JPEG bytes in a new timestamped folder under
  `Laptop_code/received_images/` or your chosen destination. The Pi holds
  camera frames in memory only. Use non-sensitive test photos.
- The viewer shows the latest preview, total images saved in this session,
  recent receive rate, file size and time since the last save.
- Each JPEG is limited to 16 MiB and 20 megapixels. The receiver decodes it
  and finishes writing the file before acknowledging it. An interrupted
  transfer gets up to three retries. Repeating a confirmed frame ID with the
  same data leaves one file. Restarting the receiver creates a new pairing.
- The sensor clock sets the target rate. The Pi waits for each save confirmation
  before fetching the next image. Slow storage or Wi-Fi can cause skipped
  capture intervals. Lower the frame rate, image dimensions or quality if needed.

## Connection checks

- Verify the Pi is using the laptop's Wi-Fi IPv4 address. Loopback
  (`127.0.0.1`) only works when both programs run on the same computer.
- Check the selected port and the laptop's private-network firewall settings.
  Guest Wi-Fi may isolate devices. Use a network that allows local connections.
  No router port forwarding is required.
- If the port is busy, choose another port in the viewer, restart the listener
  and use **Copy Pi command** again. The Pi accepts `--port 5002`, for example.
- Only one Pi can connect at a time. If the receiver was restarted, restart
  the sender and compare the new fingerprint before entering the new code.

## Local verification

With the laptop dependencies installed, run the following from `WIFI` in
PowerShell. This uses a simulated camera and real encrypted loopback sockets.
The optional viewer check uses a hidden Tk window. The model test uses
both checkpoints and two images in the shared polyp_v3 test split.

On the laptop GPU, both versions kept the base rate for the negative sample.
The polyp sample triggered a boost at 89.73% confidence for V2.09 and 93.32%
for V1. A solid orange 320 × 240 JPEG also triggered a boost at 32.78%
for V2.09 and 52.45% for V1.
This false positive shows why an increased capture rate alone cannot identify
a lesion. The test prints the orange result separately. These examples check
the control logic and do not estimate model accuracy.

```powershell
$env:TEST_WIFI_UI = "1"
$env:TEST_WIFI_MODEL = "1"
.\Laptop_code\.venv\Scripts\python.exe -m unittest -v test_wifi
```

To review the actual receiver boxes on 12 selected validation examples, run
the following from `WIFI` with a fresh output folder. Open `Open_review.html`
inside that folder to compare the dataset labels and the actual Wi-Fi previews.

```powershell
.\Laptop_code\.venv\Scripts\python.exe -B -m Preview_check.run ".\V209_review"
```

The camera sender uses the [Picamera2 request API](https://github.com/raspberrypi/picamera2/blob/main/picamera2/request.py)
to encode each selected frame as a JPEG in memory.
