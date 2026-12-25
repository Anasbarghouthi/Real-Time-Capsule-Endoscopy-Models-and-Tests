#!/usr/bin/env python3
"""Desktop receiver for the Pi camera link. Run --demo without radio hardware."""

import argparse
import io
import queue
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk

from PIL import Image, ImageDraw, ImageTk

if __package__:
    from .pluto_link import Receiver, URI, bursts, open_radio
else:
    from pluto_link import Receiver, URI, bursts, open_radio


def demo_stream(stop):
    """Local modem loopback with a moving test target. No hardware or RF."""
    frame = 0
    while not stop.is_set():
        frame += 1
        image = Image.new("RGB", (640, 480), "#172c40")
        draw = ImageDraw.Draw(image)
        for i, color in enumerate(("#25b7ad", "#f6b443", "#ec715c", "#5797ef")):
            draw.rectangle((80 + i * 120, 100, 199 + i * 120, 215), fill=color)
        x = 98 + (frame * 22) % 440
        draw.ellipse((x - 18, 265, x + 18, 301), fill="white")
        draw.text((80, 360), f"LOCAL TEST PATTERN   /   FRAME {frame:05d}", fill="white")
        data = io.BytesIO()
        image.save(data, format="JPEG", quality=82)
        for block in bursts(data.getvalue(), 0, frame, 1):
            if stop.wait(0.08):
                return
            yield block
        stop.wait(0.5)


def save_image(directory, session, frame, jpeg):
    with Image.open(io.BytesIO(jpeg), formats=["JPEG"]) as source:
        if source.width * source.height > 20_000_000:
            raise ValueError("Image too large")
        source.load()
        preview = source.convert("RGB")
    name = f"{session:08x}_{frame:06d}.jpg"
    pending = directory / (name + ".part")
    pending.write_bytes(jpeg)
    pending.replace(directory / name)
    return name, preview


def receive(uri, frequency, directory, demo, stop, events):
    radio = None
    try:
        rx = Receiver()
        if demo:
            stream = demo_stream(stop)
        else:
            radio = open_radio(uri, frequency)
        directory.mkdir(parents=True)
        events.put(("ready", str(directory)))
        saved = rejected = gaps = 0
        last_session = last_frame = None
        updated = 0
        while not stop.is_set():
            if demo:
                samples = next(stream, None)
                if samples is None:
                    break
            else:
                samples = radio.rx()
            for session, frame, jpeg in rx.feed(samples):
                try:
                    name, image = save_image(directory, session, frame, jpeg)
                except (ValueError, Image.DecompressionBombError, OSError) as exc:
                    if isinstance(exc, OSError) and (exc.errno or exc.filename):
                        raise
                    rejected += 1
                    continue
                saved += 1
                if last_session == session:
                    gaps += max(0, frame - last_frame - 1)
                    last_frame = max(last_frame, frame)
                else:
                    last_session, last_frame = session, frame
                events.put(("picture", (image, name, len(jpeg), saved, gaps, time.monotonic())))
            now = time.monotonic()
            if now - updated >= 0.12 or demo:
                events.put(("stats", (rx.valid, rx.modem.bad, rx.recovered, rx.expired,
                                      rx.failed + rejected, rx.progress, rx.last_packet)))
                updated = now
    except Exception as exc:
        events.put(("error", str(exc) or type(exc).__name__))
    finally:
        if radio is not None:
            try:
                radio.rx_destroy_buffer()
            except Exception as exc:
                events.put(("error", str(exc)))
        events.put(("end", None))


class Window:
    def __init__(self, root, args):
        self.root = root
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.running = False
        self.last = self.packet_time = None
        self.demo = False
        self.error = False
        root.title("Pluto Camera  |  Image receiver")
        root.geometry("1010x710")
        root.minsize(890, 640)
        root.configure(bg="#f2f5f8")
        root.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TButton", padding=(12, 7), font=("Segoe UI", 10))
        style.configure("Start.TButton", background="#00786e", foreground="white")
        style.map("Start.TButton", background=[("active", "#006359"), ("disabled", "#82959c")])
        style.configure("TProgressbar", background="#008a7b", troughcolor="#e5ecf1")

        def label(parent, text, size=10, bold=False, color="#152e41", **kw):
            return tk.Label(parent, text=text, bg=parent["bg"], fg=color,
                            font=("Segoe UI", size, "bold" if bold else "normal"), **kw)

        head = tk.Frame(root, bg="#142d40", padx=22, pady=14)
        head.pack(fill="x")
        label(head, "Pluto Camera", 17, True, "white").pack(side="left")
        self.state = label(head, "Disconnected", 11, True, "#a9d5da")
        self.state.pack(side="right")
        controls = tk.Frame(root, bg="white", padx=18, pady=12)
        controls.pack(fill="x")
        self.uri = tk.StringVar(value=args.uri)
        self.hz = tk.StringVar(value=str(args.frequency or ""))
        self.inputs = []
        for name, var, width in [("Pluto URI", self.uri, 19), ("Frequency (Hz)", self.hz, 13)]:
            label(controls, name).pack(side="left")
            entry = ttk.Entry(controls, textvariable=var, width=width)
            entry.pack(side="left", padx=(5, 14), ipady=4)
            self.inputs.append(entry)
        self.button = ttk.Button(controls, text="Start RX", style="Start.TButton",
                                 command=self.toggle)
        self.button.pack(side="right")
        for title, command in [("Local demo", lambda: self.start(True)), ("Save to…", self.select)]:
            button = ttk.Button(controls, text=title, command=command)
            button.pack(side="right", padx=6)
            self.inputs.append(button)
        self.output = args.output.resolve()
        self.path = label(root, f"Save to   {self.output}", 9, color="#495c6c", anchor="w")
        self.path.pack(side="bottom", fill="x", padx=20, pady=(0, 12))
        self.message = label(root, "Start RX before transmitting from the Pi.", 10,
                             anchor="w", justify="left", wraplength=835)
        self.message.pack(side="bottom", fill="x", padx=20, pady=8)
        body = tk.Frame(root, bg=root["bg"])
        body.pack(fill="both", expand=True, padx=18, pady=(18, 0))
        sidebar = tk.Frame(body, bg="white", width=268, padx=16, pady=16)
        sidebar.pack(side="right", fill="y", padx=(14, 0))
        sidebar.pack_propagate(False)
        label(sidebar, "Transfer status", 13, True).pack(anchor="w")
        self.progress = label(sidebar, "Waiting for packets", 10)
        self.progress.pack(anchor="w", pady=(12, 4))
        self.bar = ttk.Progressbar(sidebar, maximum=100)
        self.bar.pack(fill="x", pady=(0, 14))
        self.metrics = {}
        for key in ["Images saved", "Valid packets", "Packet CRC errors",
                    "Recovered chunks", "Incomplete images", "Rejected images",
                    "Frame gaps", "Last image age", "Last image size"]:
            row = tk.Frame(sidebar, bg="white")
            row.pack(fill="x", pady=6)
            label(row, key, 10, color="#486072").pack(side="left")
            self.metrics[key] = label(row, "—", 10, True)
            self.metrics[key].pack(side="right")
        self.caption = label(body, "No verified image yet", 10, True)
        self.caption.pack(side="bottom", pady=(7, 0))
        self.view = tk.Canvas(body, bg="#101f2c", highlightthickness=0)
        self.view.pack(fill="both", expand=True)
        self.image = None
        self.view.bind("<Configure>", self.draw)
        root.after(75, self.poll)
        if args.demo:
            root.after(150, lambda: self.start(True))

    def draw(self, event=None):
        self.view.delete("all")
        w, h = self.view.winfo_width(), self.view.winfo_height()
        if self.image is None or min(w, h) < 2:
            self.view.create_text(w/2, h/2, text="Camera preview", fill="#97afc2",
                                  font=("Segoe UI", 16))
            return
        scale = min(w / self.image.width, h / self.image.height)
        size = tuple(max(1, int(x * scale)) for x in self.image.size)
        self.photo = ImageTk.PhotoImage(self.image.resize(size, Image.Resampling.BILINEAR))
        self.view.create_image(w/2, h/2, image=self.photo)

    def select(self):
        folder = filedialog.askdirectory()
        if folder:
            self.output = Path(folder)
            self.path.config(text=f"Save to   {self.output}")

    def toggle(self):
        if self.running:
            self.stop.set()
            self.button.config(text="Stopping…", state="disabled")
        else:
            self.start(False)

    def start(self, demo):
        if self.running:
            return
        hz = self.hz.get().strip()
        if not demo and (not self.uri.get().strip() or not hz.isdecimal()
                         or len(hz) > 10 or not 325_000_000 <= int(hz) <= 3_800_000_000):
            self.message.config(text="Enter a Pluto URI and the same frequency in Hz as the Pi.")
            return
        self.stop.clear()
        self.running, self.demo, self.error = True, demo, False
        self.image = self.last = self.packet_time = None
        self.draw()
        self.caption.config(text="No verified image yet")
        self.state.config(text="Starting…")
        self.message.config(text="Starting local simulation…" if demo else "Opening laptop Pluto…")
        self.bar["value"] = 0
        self.progress.config(text="Waiting for packets")
        for value in self.metrics.values():
            value.config(text="0")
        for item in self.inputs:
            item.config(state="disabled")
        self.button.config(text="Stop")
        folder = ("demo_" if demo else "rx_") + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        threading.Thread(target=receive, daemon=True,
                         args=(self.uri.get().strip(), 0 if demo else int(hz),
                               self.output / folder, demo, self.stop, self.events)).start()

    def poll(self):
        while not self.events.empty():
            kind, data = self.events.get()
            if kind == "ready":
                self.path.config(text=f"Saving to   {data}")
                self.message.config(text="Local simulation only. No radio connected." if self.demo
                                    else "Receiver ready. Waiting for a verified image.")
            elif kind == "stats":
                *values, progress, self.packet_time = data
                for key, value in zip(list(self.metrics)[1:6], values):
                    self.metrics[key].config(text=str(value))
                if progress:
                    frame, total, count = progress
                    self.bar["value"] = total * 100 / count
                    self.progress.config(text=f"Frame {frame}    {total}/{count} chunks")
                elif self.bar["value"] < 100:
                    self.bar["value"] = 0
                    self.progress.config(text="Waiting for packets")
            elif kind == "picture":
                self.image, name, length, saved, gaps, self.last = data
                self.caption.config(text=f"{name}    •    {self.image.width} × {self.image.height}")
                self.metrics["Images saved"].config(text=str(saved))
                self.metrics["Frame gaps"].config(text=str(gaps))
                self.metrics["Last image size"].config(text=f"{length / 1024:.1f} KB")
                self.message.config(text=("DEMO   " if self.demo else "") +
                                    "Image CRC passed. JPEG decoded and saved.")
                self.draw()
            elif kind == "error":
                self.error = True
                self.message.config(text=f"Receiver error: {data}")
            elif kind == "end":
                self.running = False
                self.state.config(text="Receiver error" if self.error else "Stopped")
                self.button.config(text="Start RX", state="normal")
                for item in self.inputs:
                    item.config(state="normal")
        if self.running:
            now = time.monotonic()
            if self.last:
                self.metrics["Last image age"].config(text=f"{now - self.last:.1f} s")
            if self.demo:
                self.state.config(text="LOCAL DEMO   •   No RF")
            elif self.packet_time:
                self.state.config(text="Receiving packets" if now - self.packet_time < 3
                                  else "No recent packets")
            elif self.message.cget("text").startswith("Receiver ready"):
                self.state.config(text="Listening   •   No packets yet")
        self.root.after(75, self.poll)

    def close(self):
        self.stop.set()
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uri", default=URI)
    parser.add_argument("--frequency", type=int, help="Prefill frequency in Hz")
    parser.add_argument("--output", type=Path, default=Path("received_images"))
    parser.add_argument("--demo", action="store_true", help="Start a local simulation")
    args = parser.parse_args()
    root = tk.Tk()
    Window(root, args)
    root.mainloop()


if __name__ == "__main__":
    main()
