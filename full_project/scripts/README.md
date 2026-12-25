# Model scripts

| Script | Purpose |
| --- | --- |
| `check_training_readiness.py` | Check dataset integrity and the training environment |
| `prepare_training_dataset.py` | Legacy V3 builder. Requires a separately supplied combined dataset via `--source` and a fresh `--output` |
| `test_preparation.py` | Run preparation and model-selection checks |
| `train_yolo_model.py` | Check the data and train a YOLO detector |
| `test_yolo_model.py` | Evaluate a trained detector |

Default dataset and new output locations are in the shared `Data` folder;
see the [project map](../README.md). The scripts accept options for custom
paths. Use `--help` with a script to see its options.

From PowerShell in `full_project`:

```powershell
# Check the dataset without training
& .\.venv\Scripts\python.exe scripts\train_yolo_model.py --check-only

# Train a new model and evaluate the test split afterwards
& .\.venv\Scripts\python.exe scripts\train_yolo_model.py --test-after

# Evaluate a trained model
& .\.venv\Scripts\python.exe scripts\test_yolo_model.py
```

`../run_all.ps1` runs the checks, training, evaluation and application in order.
