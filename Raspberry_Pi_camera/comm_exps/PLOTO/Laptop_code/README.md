# Laptop image receiver

Open PowerShell in this folder. Use Python 3.10 or newer with Tkinter. Start the laptop receiver before transmitting from the Pi.

## Laptop setup on Windows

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

## Bench connections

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

References: [Analog Devices Python setup](https://analogdevicesinc.github.io/pyadi-iio/guides/quick.html),
[buffer handling](https://analogdevicesinc.github.io/pyadi-iio/buffers/index.html)
and [Pluto transmit guide](https://analogdevicesinc.github.io/system-level/tools/pluto/users/transmit/).
