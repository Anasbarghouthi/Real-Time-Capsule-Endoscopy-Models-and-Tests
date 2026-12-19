# Raspberry Pi camera over Wi-Fi

Connect the Pi and Windows laptop to the same private Wi-Fi network. The Pi
sends JPEGs directly to the laptop using a paired TLS connection over TCP.
Keep each device's folder together. Python 3.10 or newer is recommended.

## 1. Start the laptop first

Open PowerShell in `Laptop_code`. Install the dependencies once and launch the viewer.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ipconfig
.\.venv\Scripts\python.exe laptop_receiver.py
```

1. Find the **IPv4 Address** under the active Wi-Fi adapter in `ipconfig`.
   Select or type that address in the viewer. Leave the port at **5001**.
2. Choose where to save the images, then click **Start receiver**.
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
# Continuous capture at the defaults of 2 fps, 640 × 480 and JPEG quality 85
python3 pi_sender.py 192.168.1.50

# One hundred photographs at a target of 5 fps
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
The optional viewer check uses a hidden Tk window.

```powershell
$env:TEST_WIFI_UI = "1"
.\Laptop_code\.venv\Scripts\python.exe -m unittest -v test_wifi
```

The camera sender uses the [Picamera2 request API](https://github.com/raspberrypi/picamera2/blob/main/picamera2/request.py)
to encode each selected frame as a JPEG in memory.
