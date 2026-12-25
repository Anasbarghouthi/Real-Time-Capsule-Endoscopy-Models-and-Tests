# Raspberry Pi camera and Pluto transmitter

Open Bash in this folder on Raspberry Pi OS with Python 3.10 or newer and a CSI camera. Start the laptop receiver before transmitting.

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

## Raspberry Pi OS setup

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

The transmitter sends unencrypted images. Use non-sensitive test images only. Check the laptop save count to confirm delivery.

References: [Analog Devices Python setup](https://analogdevicesinc.github.io/pyadi-iio/guides/quick.html),
[buffer handling](https://analogdevicesinc.github.io/pyadi-iio/buffers/index.html)
and [Pluto transmit guide](https://analogdevicesinc.github.io/system-level/tools/pluto/users/transmit/).
