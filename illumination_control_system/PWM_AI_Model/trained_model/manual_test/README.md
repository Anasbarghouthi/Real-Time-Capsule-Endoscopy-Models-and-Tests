# Manual PWM model test pack

This pack contains 72 images selected only from the held-out test split: one image for each of
18 optical conditions at each of four resolution tiers. None of these images were used to fit
the model weights.

## One-by-one graphical test

From `PWM_AI_Model` run:

```powershell
..\..\full_project\.venv\Scripts\python.exe trained_model\scripts\manual_test_gui.py
```

Click **Run Model**, compare the expected and predicted results, then mark the case correct or
incorrect. Reviews are saved to `review_results.csv`.

## Command-line test

```powershell
..\..\full_project\.venv\Scripts\python.exe trained_model\scripts\manual_test_runner.py --case 1
..\..\full_project\.venv\Scripts\python.exe trained_model\scripts\manual_test_runner.py --all
```

An automatic pass means PWM error is at most 5 percentage points and both safety flags match.
It is only a software check against synthetic labels—not proof of safe capsule operation.
