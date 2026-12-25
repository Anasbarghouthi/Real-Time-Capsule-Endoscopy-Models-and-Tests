"""Upload any image and receive brightness measurements and PWM configuration."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageOps, ImageTk

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from project_data_paths import DATA_ROOT, PATHS, resolve_image_input
from pwm_controller import SUPPORTED_EXTENSIONS, led_circle_layout, recommend_led_pwms


class PwmImageApp:
    def __init__(self, window: tk.Tk) -> None:
        self.window = window
        self.image_path: Path | None = None
        self.preview: ImageTk.PhotoImage | None = None
        self.preview_base: Image.Image | None = None

        window.title("Image Brightness to PWM")
        window.geometry("980x650")
        window.minsize(820, 560)
        window.columnconfigure(0, weight=3)
        window.columnconfigure(1, weight=2)
        window.rowconfigure(0, weight=1)

        left = ttk.Frame(window, padding=16)
        right = ttk.Frame(window, padding=16)
        left.grid(row=0, column=0, sticky="nsew")
        right.grid(row=0, column=1, sticky="nsew")
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)

        ttk.Button(left, text="Upload image", command=self.choose_image).grid(row=0, column=0, pady=(0, 12))
        self.image_label = ttk.Label(left, text="Choose any JPG, PNG, BMP, TIFF, GIF, or WebP image", anchor="center")
        self.image_label.grid(row=1, column=0, sticky="nsew")

        ttk.Label(right, text="PWM settings", font=("Segoe UI", 15, "bold")).pack(anchor="w")
        form = ttk.Frame(right)
        form.pack(fill="x", pady=12)
        ttk.Label(form, text="Number of LEDs (1–8)").grid(row=0, column=0, sticky="w", pady=4)
        self.led_count = tk.StringVar(value="8")
        led_selector = ttk.Spinbox(form, from_=1, to=8, textvariable=self.led_count, width=10)
        led_selector.grid(row=0, column=1, sticky="e", padx=(12, 0), pady=4)
        self.current_pwm = self._field(form, 1, "Current PWM duty (%)", "50")
        self.target = self._field(form, 2, "Target brightness (%)", "50")
        self.minimum = self._field(form, 3, "Minimum PWM (%)", "5")
        self.maximum = self._field(form, 4, "Maximum PWM (%)", "100")
        ttk.Button(right, text="Measure and calculate", command=self.analyze).pack(fill="x")

        self.output = tk.Text(right, height=20, width=45, font=("Consolas", 10), state="disabled")
        self.output.pack(fill="both", expand=True, pady=(12, 0))
        self._show("Upload an image to calculate LED PWM values.")

    @staticmethod
    def _field(parent: ttk.Frame, row: int, label: str, default: str) -> ttk.Entry:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=4)
        entry = ttk.Entry(parent, width=12)
        entry.insert(0, default)
        entry.grid(row=row, column=1, sticky="e", padx=(12, 0), pady=4)
        parent.columnconfigure(0, weight=1)
        return entry

    def _show(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def choose_image(self) -> None:
        extensions = " ".join(f"*{extension}" for extension in sorted(SUPPORTED_EXTENSIONS))
        selected = filedialog.askopenfilename(
            initialdir=str(DATA_ROOT / PATHS["images"]),
            filetypes=[("Image files", extensions), ("All files", "*.*")],
        )
        if not selected:
            return
        self.image_path = Path(selected)
        try:
            with Image.open(self.image_path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((560, 540), Image.Resampling.LANCZOS)
                self.preview_base = image.copy()
        except Exception as error:
            messagebox.showerror("Invalid image", str(error))
            self.image_path = None
            return
        self.analyze()

    def render_preview(self, led_count: int) -> None:
        if self.preview_base is None:
            return
        image = self.preview_base.copy()
        drawing = ImageDraw.Draw(image)
        line_width = max(2, round(min(image.size) / 180))
        for index, (center_x, center_y, radius) in enumerate(led_circle_layout(*image.size, led_count), start=1):
            color = (0, 220, 255)
            drawing.ellipse(
                (center_x - radius, center_y - radius, center_x + radius, center_y + radius),
                outline=color,
                width=line_width,
            )
            drawing.text((center_x - 5, center_y - 7), str(index), fill=(255, 255, 0), stroke_width=2, stroke_fill=(0, 0, 0))
        self.preview = ImageTk.PhotoImage(image)
        self.image_label.configure(image=self.preview, text="")

    def analyze(self) -> None:
        if self.image_path is None:
            messagebox.showinfo("Upload image", "Choose an image first.")
            return
        try:
            led_count = int(self.led_count.get())
            result = recommend_led_pwms(
                self.image_path,
                led_count=led_count,
                current_pwm_percent=float(self.current_pwm.get()),
                target_brightness_percent=float(self.target.get()),
                minimum_pwm_percent=float(self.minimum.get()),
                maximum_pwm_percent=float(self.maximum.get()),
            )
        except Exception as error:
            messagebox.showerror("Could not calculate PWM", str(error))
            return
        self.render_preview(led_count)
        pwm_lines = "\n".join(
            f"LED {index} PWM: {pwm:.2f}%" for index, pwm in enumerate(result.led_pwm_percent, start=1)
        )
        self._show(f"Brightness: {result.brightness_percent:.2f}%\n\n{pwm_lines}")


def run_cli(image: Path, arguments: argparse.Namespace) -> None:
    result = recommend_led_pwms(
        image,
        led_count=arguments.leds,
        current_pwm_percent=arguments.current_pwm,
        target_brightness_percent=arguments.target,
        minimum_pwm_percent=arguments.minimum,
        maximum_pwm_percent=arguments.maximum,
    )
    print(
        json.dumps(
            {
                "brightness_percent": result.brightness_percent,
                "pwm_percent": {
                    f"LED_{index}": pwm for index, pwm in enumerate(result.led_pwm_percent, start=1)
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", type=Path, help="Image path; omit it to open the GUI")
    parser.add_argument("--leds", type=int, choices=range(1, 9), default=8)
    parser.add_argument("--current-pwm", type=float, default=50.0)
    parser.add_argument("--target", type=float, default=50.0)
    parser.add_argument("--minimum", type=float, default=5.0)
    parser.add_argument("--maximum", type=float, default=100.0)
    args = parser.parse_args()
    if args.image:
        run_cli(resolve_image_input(args.image), args)
    else:
        root = tk.Tk()
        PwmImageApp(root)
        root.mainloop()

