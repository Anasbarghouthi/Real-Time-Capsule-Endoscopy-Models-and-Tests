"""Active-high LED bench only. Exclusive control of a PCA9685 on I2C bus 1."""
import threading
import time
from control import STEP, check_vector

OFF = [0, 0, 0, 16]
I2C_BUS = 1  # Linux selects SDA1 and SCL1 through the Pi's hardware I2C driver.
I2C_DEVICE = f"/dev/i2c-{I2C_BUS}"


def wiring(address, channels):
    return (
        f"PCA9685 at 0x{address:02X} on {I2C_DEVICE} (Pi physical header pins)\n"
        "Pin 1 (3.3 V) -> VCC, pin 6 (GND) -> GND\n"
        "Pin 3 (GPIO2/SDA1) -> SDA, pin 5 (GPIO3/SCL1) -> SCL\n"
        "Keep V+ separate from VCC. OE must be low to enable outputs.\n"
        "Driver inputs in image order: " + ", ".join(f"CH{ch}" for ch in channels)
    )


class Board:
    def __init__(self, bus, address, channels, maximum, timeout=4):
        self.bus, self.addr = bus, address
        if len(channels) != 4 or len(set(channels)) != 4 or any(i not in range(16) for i in channels):
            raise ValueError("Choose four different channels from 0 to 15")
        if not 1 <= maximum <= 60:
            raise ValueError("MAX must be 1 to 60")
        self.channels, self.maximum = channels, maximum
        self.values = [0.0]*4
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.timeout = timeout
        self.deadline = None

    def register(self, register, value):
        if self.bus is not None:
            self.bus.write_byte_data(self.addr, register, value)

    def off(self):
        self.register(0xFD, 0x10)  # ALL_LED_OFF_H full off for all 16 outputs
        self.values = [0.0]*4

    def __enter__(self):
        try:
            self.off()
            self.register(0, 0x30)   # sleep + auto increment
            self.register(1, 0x04)   # active high, totem pole
            self.register(0xFE, 5)   # nominal 1 kHz with 25 MHz internal oscillator
            self.register(0, 0x20)
            time.sleep(.001)
            self.off()
            self.thread = threading.Thread(target=self.watch, daemon=True)
            self.thread.start()
            return self
        except BaseException:
            if self.bus is not None:
                try:
                    self.off()
                finally:
                    self.bus.close()
            raise

    def watch(self):
        while not self.stop.wait(.05):
            with self.lock:
                if self.deadline and time.monotonic() >= self.deadline:
                    self.stop.set()
                    print("Watchdog expired. Switching all channels off.", flush=True)
                    self.off()
                    return

    def apply(self, values, initial=False):
        check_vector(values, self.maximum)
        if initial and max(values) > 10:
            raise ValueError("Startup limited to 10%")
        with self.lock:
            if self.stop.is_set() or (self.deadline and time.monotonic() >= self.deadline):
                raise TimeoutError("PWM command expired")
            if not initial and any(abs(a-b) > STEP+1e-6 for a,b in zip(self.values,values)):
                raise ValueError("PWM step exceeds 5 percentage points")
            if self.bus is not None:
                for ch, percent in zip(self.channels, values):
                    ticks = round(4096*percent/100)
                    data = [0,0,ticks & 255,ticks >> 8] if ticks else OFF
                    self.bus.write_i2c_block_data(self.addr, 6+4*ch, data)
            self.values = values.copy()
            self.deadline = time.monotonic()+self.timeout

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()
        try:
            self.off()
        finally:
            if self.bus is not None:
                self.bus.close()


def open_bus():
    try:
        from smbus import SMBus
    except ImportError:
        from smbus2 import SMBus
    try:
        return SMBus(I2C_BUS)
    except FileNotFoundError as exc:
        raise SystemExit(
            f"{I2C_DEVICE} missing. Enable I2C in sudo raspi-config > Interface Options, "
            "reboot and run make check-pwm."
        ) from exc
    except PermissionError as exc:
        raise SystemExit(f"Cannot access {I2C_DEVICE}. Check your user's i2c group access.") from exc


def read_mode1(bus, address):
    try:
        return bus.read_byte_data(address, 0)
    except OSError as exc:
        raise SystemExit(
            f"Cannot read MODE1 at 0x{address:02X} on {I2C_DEVICE}: {exc}. "
            "Power down and check VCC, GND, SDA, SCL and the address jumpers."
        ) from exc
