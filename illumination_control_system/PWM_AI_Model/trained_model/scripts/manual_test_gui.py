"""Graphical one-by-one reviewer for the held-out PWM test pack."""

from __future__ import annotations

import csv
import sys
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT.parents[2]))
from project_data_paths import image_path

from pwm_ai.inference import PwmPredictor  # noqa: E402
from scripts.manual_test_runner import evaluate_case  # noqa: E402


class ManualTestApp:
    def __init__(self, window: tk.Tk) -> None:
        self.window = window
        self.test_root = image_path("PWM_AI_Model/trained_model/manual_test")
        with (self.test_root / "cases.csv").open(encoding="utf-8", newline="") as handle:
            self.cases = list(csv.DictReader(handle))
        self.predictor = PwmPredictor(PROJECT_ROOT / "artifacts" / "tiny_mlp_v1")
        self.index = 0
        self.current_result: dict[str, object] | None = None
        self.photo: ImageTk.PhotoImage | None = None
        self.reviews_path = self.test_root / "review_results.csv"
        self.reviews: dict[int, dict[str, object]] = {}

        window.title("PWM AI Manual Test — Held-out Cases")
        window.geometry("1120x760")
        window.minsize(940, 640)
        window.columnconfigure(0, weight=3)
        window.columnconfigure(1, weight=2)
        window.rowconfigure(0, weight=1)

        left = ttk.Frame(window, padding=12)
        right = ttk.Frame(window, padding=12)
        left.grid(row=0, column=0, sticky="nsew")
        right.grid(row=0, column=1, sticky="nsew")
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)

        self.title_label = ttk.Label(left, font=("Segoe UI", 13, "bold"))
        self.title_label.grid(row=0, column=0, pady=(0, 10))
        self.image_label = ttk.Label(left, anchor="center")
        self.image_label.grid(row=1, column=0, sticky="nsew")

        ttk.Label(right, text="Expected vs model result", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        self.details = tk.Text(right, width=46, height=24, font=("Consolas", 10), state="disabled")
        self.details.pack(fill="both", expand=True, pady=10)
        ttk.Label(right, text="Reviewer note").pack(anchor="w")
        self.note = ttk.Entry(right)
        self.note.pack(fill="x", pady=(3, 10))

        controls = ttk.Frame(right)
        controls.pack(fill="x")
        ttk.Button(controls, text="Previous", command=self.previous).grid(row=0, column=0, padx=3, pady=3)
        ttk.Button(controls, text="Run Model", command=self.run_model).grid(row=0, column=1, padx=3, pady=3)
        ttk.Button(controls, text="Next", command=self.next).grid(row=0, column=2, padx=3, pady=3)
        ttk.Button(controls, text="Mark Correct", command=lambda: self.save_review("correct")).grid(row=1, column=0, padx=3, pady=3)
        ttk.Button(controls, text="Mark Incorrect", command=lambda: self.save_review("incorrect")).grid(row=1, column=1, padx=3, pady=3)
        ttk.Button(controls, text="Exit", command=window.destroy).grid(row=1, column=2, padx=3, pady=3)
        for column in range(3):
            controls.columnconfigure(column, weight=1)

        self.load_case()

    def set_details(self, content: str) -> None:
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", content)
        self.details.configure(state="disabled")

    def load_case(self) -> None:
        row = self.cases[self.index]
        self.current_result = None
        self.note.delete(0, "end")
        self.title_label.configure(
            text=f"Case {row['case_id']} of {len(self.cases)} — {row['condition']} / {row['resolution_tier']}"
        )
        image = Image.open(self.test_root / row["image"]).convert("RGB")
        image.thumbnail((650, 600), Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(image)
        self.image_label.configure(image=self.photo)
        expected = (
            f"EXPECTED\n"
            f"PWM:             {float(row['expected_pwm_percent']):8.3f}%\n"
            f"Action:          {row['expected_action']:>8}\n"
            f"Overexposed:     {row['expected_overexposed']:>8}\n"
            f"Invalid frame:   {row['expected_invalid_frame']:>8}\n"
            f"Confidence:      {float(row['expected_confidence']):8.3f}\n"
            f"Clearness:       {float(row['clearness_score_percent']):8.3f}%\n"
            f"Mean luminance:  {float(row['mean_luma']):8.3f}\n\n"
            "Click 'Run Model' to evaluate this image."
        )
        self.set_details(expected)

    def run_model(self) -> None:
        row = self.cases[self.index]
        try:
            result = evaluate_case(self.predictor, self.test_root, row)
        except Exception as error:
            messagebox.showerror("Inference error", str(error))
            return
        self.current_result = result
        status = "PASS" if result["automatic_pass"] else "FAIL / REVIEW"
        text = (
            f"CASE {row['case_id']} — {status}\n\n"
            f"                         EXPECTED   PREDICTED\n"
            f"PWM percent:             {float(row['expected_pwm_percent']):8.3f}   {result['predicted_pwm_percent']:8.3f}\n"
            f"PWM error:                           {result['pwm_error_percent']:+8.3f}\n"
            f"Overexposed flag:        {int(row['expected_overexposed']):8d}   {result['predicted_overexposed']:8d}\n"
            f"Overexposure probability:            {result['overexposure_probability']:8.4f}\n"
            f"Invalid-frame flag:      {int(row['expected_invalid_frame']):8d}   {result['predicted_invalid_frame']:8d}\n"
            f"Invalid probability:                 {result['invalid_frame_probability']:8.4f}\n"
            f"Model confidence:                     {result['predicted_confidence']:8.4f}\n\n"
            "Automatic PASS requires |PWM error| <= 5 and both flags correct.\n"
            "Use Mark Correct/Incorrect for your manual decision."
        )
        self.set_details(text)

    def save_review(self, decision: str) -> None:
        if self.current_result is None:
            messagebox.showinfo("Run model first", "Click Run Model before saving your review.")
            return
        case_id = int(self.current_result["case_id"])
        self.reviews[case_id] = {
            **self.current_result,
            "reviewer_decision": decision,
            "reviewer_note": self.note.get().strip(),
            "reviewed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        rows = [self.reviews[key] for key in sorted(self.reviews)]
        with self.reviews_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        messagebox.showinfo("Review saved", f"Case {case_id} marked {decision}.")

    def previous(self) -> None:
        self.index = (self.index - 1) % len(self.cases)
        self.load_case()

    def next(self) -> None:
        self.index = (self.index + 1) % len(self.cases)
        self.load_case()


if __name__ == "__main__":
    root = tk.Tk()
    ManualTestApp(root)
    root.mainloop()

