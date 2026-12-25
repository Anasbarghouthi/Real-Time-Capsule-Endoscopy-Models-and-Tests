#!/usr/bin/env python3
"""Desktop viewer for the Wi-Fi camera experiment."""

import argparse
import socket
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import ImageTk

if __package__:
    from .detector import DEFAULT_MODEL, WIFI_MODELS
    from .receiver import Receiver
else:
    from detector import DEFAULT_MODEL, WIFI_MODELS
    from receiver import Receiver

NAVY, PANEL, MUTED, MINT = "#0c1726", "#14253a", "#acbfd3", "#56e0bf"


def local_addresses():
    try:
        hosts = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        ips = sorted({entry[4][0] for entry in hosts if not entry[4][0].startswith("127.")})
    except OSError:
        ips = []
    return ips + ["127.0.0.1"]


def label(parent, text, size=10, color="white", bold=False, **kwargs):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w",
                    font=("Segoe UI", size, "bold" if bold else "normal"), **kwargs)


class Viewer:
    def __init__(self, root, version=DEFAULT_MODEL):
        self.root = root
        self.server = self.last = self.photo = None
        self.closing = False
        self.folder = Path(__file__).resolve().parent / "received_images"
        root.title("Wi-Fi camera  |  Laptop receiver")
        root.geometry("1050x690")
        root.minsize(940, 635)
        root.configure(bg=NAVY, padx=22, pady=18)
        root.protocol("WM_DELETE_WINDOW", self.close)

        top = tk.Frame(root, bg=NAVY)
        top.pack(fill="x", pady=(0, 16))
        label(top, "Wi-Fi camera", 19, bold=True).pack(side="left")
        self.toggle = tk.Button(top, text="Start receiver", command=self.toggle_server,
                                font=("Segoe UI", 11, "bold"), relief="flat", bg=MINT,
                                fg=NAVY, padx=15, pady=7, cursor="hand2")
        self.toggle.pack(side="right")
        self.status = label(top, "Ready to start", 10, MUTED, wraplength=470)
        self.status.pack(side="right", padx=18)

        side = tk.Frame(root, bg=PANEL, width=315)
        side.pack(side="right", fill="y", padx=(16, 0))
        side.pack_propagate(False)
        inside = tk.Frame(side, bg=PANEL)
        inside.pack(fill="both", expand=True, padx=18, pady=15)
        label(inside, "Connection", 14, bold=True).pack(fill="x")
        label(inside, "Laptop Wi-Fi IPv4 address", color=MUTED).pack(fill="x", pady=(10, 4))
        row = tk.Frame(inside, bg=PANEL)
        row.pack(fill="x")
        self.host = ttk.Combobox(row, values=local_addresses(), font=("Consolas", 11), width=16)
        self.host.current(0)
        self.host.pack(side="left", fill="x", expand=True)
        self.port = ttk.Entry(row, width=6, font=("Consolas", 11))
        self.port.insert(0, "5001")
        self.port.pack(side="right", padx=(8, 0))
        label(inside, "Use the Wi-Fi address from ipconfig.\n127.0.0.1 is for local tests only.",
              9, MUTED, justify="left").pack(fill="x", pady=(6, 12))
        self.copy = ttk.Button(inside, text="Copy Pi command", command=self.copy_command,
                               state="disabled")
        self.copy.pack(fill="x")
        ttk.Separator(inside).pack(fill="x", pady=16)
        label(inside, "Pair the Pi", 14, bold=True).pack(fill="x")
        label(inside, "Compare this fingerprint on both devices.",
              9, MUTED, wraplength=265, justify="left").pack(fill="x", pady=(6, 3))
        self.fingerprint = label(inside, "—", 10, MINT, True)
        self.fingerprint.pack(fill="x")
        label(inside, "Enter this code on the Pi if they match.", 9, MUTED,
              wraplength=265, justify="left").pack(fill="x", pady=(10, 0))
        self.code = label(inside, "—", 20, bold=True)
        self.code.pack(fill="x")
        ttk.Separator(inside).pack(fill="x", pady=14)
        self.choose = ttk.Button(inside, text="Choose save folder…", command=self.choose_folder)
        self.choose.pack(fill="x")
        self.destination = label(inside, str(self.folder), 9, MUTED, wraplength=265, justify="left")
        self.destination.pack(fill="x", pady=6)

        left = tk.Frame(root, bg=NAVY)
        left.pack(fill="both", expand=True)
        model_row = tk.Frame(left, bg=NAVY)
        model_row.pack(fill="x")
        label(model_row, "Model", 10, bold=True).pack(side="left")
        self.version = ttk.Combobox(model_row, values=WIFI_MODELS, state="readonly",
                                    width=8, font=("Segoe UI", 10))
        self.version.current(WIFI_MODELS.index(version))
        self.version.pack(side="left", padx=(8, 12))
        self.model = label(model_row, "Polyp detector  /  Research prototype", 10, MUTED)
        self.model.pack(side="left", fill="x", expand=True)
        self.verdict = label(left, "Start the receiver to load the model", 13, bold=True)
        self.verdict.pack(fill="x", pady=(3, 10))
        stats = tk.Frame(left, bg=PANEL)
        stats.pack(side="bottom", fill="x", pady=(12, 0))
        self.values = []
        for title in ("Images saved", "Received fps", "Last size", "Last image"):
            box = tk.Frame(stats, bg=PANEL)
            box.pack(side="left", fill="x", expand=True, padx=12, pady=10)
            label(box, title, 9, MUTED).pack(fill="x")
            value = label(box, "—", 14, bold=True)
            value.pack(fill="x")
            self.values.append(value)
        self.filename = label(left, "Preview  /  No images yet", 10, MUTED)
        self.filename.pack(side="bottom", fill="x", pady=(8, 0))
        self.canvas = tk.Canvas(left, bg="#050d17", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.draw)
        self.poll()

    def choose_folder(self):
        path = filedialog.askdirectory(title="Save received photos in")
        if path:
            self.folder = Path(path)
            self.destination.config(text=path)

    def copy_command(self):
        host, port = self.server.address
        self.root.clipboard_clear()
        self.root.clipboard_append(f"python3 pi_sender.py {host} --port {port} --count 5")
        self.copy.config(text="Copied five-image command")

    def toggle_server(self):
        if self.server:
            self.server.stop()
            self.toggle.config(state="disabled", text="Stopping…")
            return
        try:
            host, port = self.host.get().strip(), int(self.port.get())
            if not host or not 1 <= port <= 65535:
                raise ValueError("Enter your Wi-Fi IPv4 address and port 1 to 65535.")
            socket.inet_pton(socket.AF_INET, host)
            if host == "0.0.0.0":
                raise ValueError("Select a single Wi-Fi address.")
            self.server = Receiver((host, port), self.folder, version=self.version.get())
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not start receiver", str(error))
            return
        self.last = None
        self.draw()
        self.version.config(state="disabled")
        self.model.config(text=f"Loading {self.version.get()}…")
        self.verdict.config(text="Wait for the pairing code before starting the Pi", fg=MUTED)
        self.filename.config(text="Preview  /  Waiting for the first JPEG")
        for value in self.values:
            value.config(text="—")
        self.values[0].config(text="0")
        for control in (self.host, self.port, self.choose):
            control.config(state="disabled")
        self.copy.config(state="disabled", text="Copy Pi command")
        self.toggle.config(text="Stop receiver", bg="#ffc79b")
        self.destination.config(text=str(self.server.folder))
        self.server.start()

    def draw(self, event=None):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.canvas.delete("all")
        if self.last is None:
            self.canvas.create_text(width//2, height//2, text="Waiting for camera images",
                                    fill=MUTED, font=("Segoe UI", 13))
        else:
            image = self.last[0].copy()
            image.thumbnail((max(1, width), max(1, height)))
            self.photo = ImageTk.PhotoImage(image)
            self.canvas.create_image(width//2, height//2, image=self.photo)

    def poll(self):
        server = self.server
        if server:
            self.status.config(text=server.status, fg=MINT)
            if server.ready.is_set() and self.code.cget("text") == "—":
                self.fingerprint.config(text=server.fingerprint)
                self.code.config(text=server.code)
                self.copy.config(state="normal")
                self.model.config(text=f"{server.model_name}  /  Research prototype  /  Threshold 25%")
                self.verdict.config(text="Waiting for the first image")
            latest = server.latest
            if latest is not None and latest is not self.last:
                self.last = latest
                self.values[0].config(text=str(latest.count))
                self.values[2].config(text=f"{latest.size / 1024:.1f} KiB")
                self.filename.config(text=f"Saved  /  {latest.name}")
                result = ("No polyp flagged" if latest.confidence is None
                          else f"Suspected polyp  {latest.confidence:.1f}%")
                command = "Boost to 10 fps" if latest.boost else "Base rate"
                self.verdict.config(text=f"{result}    /    {command}",
                                    fg="#ffb452" if latest.boost else MINT)
                self.draw()
            if not server.is_alive():
                self.server = None
                self.version.config(state="readonly")
                self.model.config(text="Polyp detector  /  Research prototype")
                self.code.config(text="—")
                self.fingerprint.config(text="—")
                self.copy.config(state="disabled")
                self.toggle.config(state="normal", text="Start receiver", bg=MINT)
                for control in (self.host, self.port, self.choose):
                    control.config(state="normal")
                if server.error and not self.closing:
                    self.model.config(text="Detector unavailable")
                    self.verdict.config(text="Receiver stopped", fg="#ffb452")
                    messagebox.showerror("Wi-Fi detector", server.error)
                else:
                    self.verdict.config(text="Receiver stopped", fg=MUTED)
        if self.last:
            age = time.monotonic() - self.last.timestamp
            self.values[1].config(text=f"{self.last.fps:.1f}" if self.server and age < 3 else "—")
            self.values[3].config(text=f"{age:.1f} s ago")
        if self.closing and self.server is None:
            self.root.destroy()
            return
        self.root.after(100, self.poll)

    def close(self):
        self.closing = True
        if self.server:
            self.server.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=WIFI_MODELS, default=DEFAULT_MODEL,
                        help="Initial Wi-Fi detector (default V2.09)")
    args = parser.parse_args()
    window = tk.Tk()
    Viewer(window, args.model)
    window.mainloop()
