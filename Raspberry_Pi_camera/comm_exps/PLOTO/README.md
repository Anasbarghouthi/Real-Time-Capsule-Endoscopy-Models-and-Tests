# Raspberry Pi camera to laptop over two ADALM-Pluto radios

Copy one complete folder to each device. Use Python 3.10 or newer.

1. [Laptop_code](Laptop_code/README.md) contains the Windows receiver and local demo. Start the receiver first.
2. [Respberry_code](Respberry_code/README.md) contains the camera and transmitter for Raspberry Pi OS. Start with five photos.

Each folder has its own requirements, commands and copy of the modem.
Keep the two copies of pluto_link.py identical when updating the protocol.
The test suite stays here and is optional on either device.

    Camera → Pi → USB data → Pluto A TX → 30 dB attenuator and coax → Pluto B RX → USB data → Laptop

Use the USB **data** port on each Pluto. For a closed bench test, use 50-ohm
SMA coax and a rated 30 dB fixed attenuator between the radios. Never connect
TX straight to RX. Leave amplifiers and antennas out of this test. Start at
the script's -30 dB gain setting. Select an authorized test frequency and
enter the identical integer value in Hz on both computers. No radio starts
transmitting just by opening the GUI.

Each computer talks to its own Pluto over USB networking. Both can normally
use `ip:192.168.2.1` because they are on separate hosts. This is the radio
address, not the other computer's address. No shared Wi-Fi network is needed.
If another network already uses that subnet, use the actual local IIO URI
from `iio_info -s` in the receiver or the transmitter's `--uri` option.

## Laptop setup on Windows

Run these commands inside `Laptop_code`.

Install the [Pluto USB drivers and native libiio](https://analogdevicesinc.github.io/documentation/solutions/platforms/pluto/get-started/drivers.html).
Use a matching 64-bit Python and libiio build. Restart the terminal after
installation. The Python bindings alone do not install the native library.

    py -3 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe laptop_receiver.py

Click **Local demo** to send a moving test pattern through the modem in memory.
Demo images go to a separate folder. **Stop** ends the demo. Select **Save to…**
if desired, enter the bench frequency in Hz, and click **Start RX** before
starting the Pi. The default destination is `received_images/rx_<timestamp>/`.

## Raspberry Pi OS setup

Run these commands inside `Respberry_code` on the Pi with a CSI camera.

    sudo apt update
    sudo apt install -y python3-venv python3-picamera2 python3-numpy python3-pil libiio-utils libiio-dev
    python3 -m venv --system-site-packages .venv
    .venv/bin/python -m pip install -r requirements.txt
    rpicam-hello --list-cameras
    iio_info -u ip:192.168.2.1

Start with five photographs. The first command prompts for the same frequency
you entered in the laptop window.

    read -rp "Bench frequency in Hz: " FREQ_HZ
    .venv/bin/python pi_transmitter.py --frequency "$FREQ_HZ" --count 5

For continuous capture, omit `--count`. To send an existing JPEG, use
`--image path/to/photo.jpg` in place of `--count 5`. This also lets you retry
a lost image without taking a new photograph. Ctrl+C stops camera acquisition
and lets outstanding images finish. A second Ctrl+C cancels the remaining queue.

The transmitter starts at **320 × 240, 1 fps, JPEG quality 75, two copies**.
Example for a higher resolution trial after the first test succeeds:

    .venv/bin/python pi_transmitter.py --frequency "$FREQ_HZ" --width 640 --height 480 --fps 2 --quality 70 --count 10

The transmitter saves photos in the shared Data location when the full
repository is present. When copied on its own, it uses `captures/`.
Use `--output` to choose a parent folder.

## How to verify delivery

1. Check **Images saved** and compare with the Pi count. After the five-frame
   test expect five distinct files. The preview updates only after packet checks,
   whole-image CRC32, JPEG decoding and a successful disk write.
2. Check **Last image age**. The last verified photograph remains visible when
   the link is idle. **Valid packets** includes duplicates and parity packets.
3. **Recovered chunks** counts repairs. **Incomplete images** counts partial
   assemblies evicted after five seconds without a packet for that image, or
   when the eight-image limit is exceeded. **Frame gaps** counts jumps between
   saved frame numbers in a session. It cannot detect missed first or last images.
   **Rejected images** counts full-image CRC or decode failures.
4. If no packets arrive, check both USB data connections, frequency in Hz,
   correct TX and RX ports, attenuator and URI. Close other programs using
   either radio. If the queue grows, reduce resolution, JPEG quality or fps.
   Use `--repeats 1` for greater throughput on a reliable bench link.

The radio sends a one-way stream of JPEG files with no acknowledgments.
The Pi logs submission to its radio. Only the receiver can confirm a save.
No encryption or sender authentication is provided. Use non-sensitive test
images only. The modem uses binary FSK at 2 MS/s and four samples per bit.
Each 256-byte chunk has a sync word, identifiers and CRC32. One parity chunk
recovers one erasure in each group of eight. With two copies the ideal ceiling
is roughly 23 kB/s of JPEG data before USB and processing delays. The saved
frame rate depends on scene detail, camera settings and radio conditions.

## Offline checks

With NumPy, Pillow and Tkinter installed, run `python -m unittest -v test_pluto_link`
from `PLOTO` or `python laptop_receiver.py --demo` from `Laptop_code`.
Neither command needs a camera or radio.

References: [Analog Devices Python setup](https://analogdevicesinc.github.io/pyadi-iio/guides/quick.html),
[buffer handling](https://analogdevicesinc.github.io/pyadi-iio/buffers/index.html)
and [Pluto transmit guide](https://analogdevicesinc.github.io/system-level/tools/pluto/users/transmit/).
