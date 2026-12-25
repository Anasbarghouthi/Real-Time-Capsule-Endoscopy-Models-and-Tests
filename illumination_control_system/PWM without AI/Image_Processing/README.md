# Image processing and PWM without AI

This program measures image brightness and calculates a suggested PWM duty
cycle for each region. It does not require a trained model or send commands to
the LEDs.

## Files

| File | Purpose |
| --- | --- |
| `main.py` | Reads color images, converts them to grayscale, and prints regional brightness statistics. |
| `pwm_duty_prediction.py` | Calculates PWM percentages for the grayscale images. |
| `Makefile` | Runs image processing and PWM calculation together. |
| `requirements.txt` | Lists the required Python packages. |
| `README.md` | Explains how to use the programs. |

When the PWM program runs, it creates or replaces `final result.txt` in this
folder. The 13-image sample manifest, an earlier result, and the optional
region-numbering illustration script are preserved in
`../../Doc/PWM_image_processing_reference/`. The manifest records the sample
images and their original dataset paths. Those paths are historical and refer
to locations before the dataset was moved.
The CSV columns describe each sample's filename, category, original path,
mean brightness, dark- and bright-pixel percentages, and regional brightness
variation. It is a record for review and is not read by the two programs.

## Where to put images

The scripts read the project root's `data_paths.json` through
`project_data_paths.py`. With the current configuration, put JPG, JPEG, or
PNG images in the sibling Data folder:

```text
Data/images/project_files/PWM without AI/Image_Processing/source/
```

Grayscale images are written to the corresponding `result/` folder under
`Data/images/project_files/PWM without AI/Image_Processing/`. Existing
numbered PNG files with the same names will be replaced. The input images are
not changed. Change `data_root` in the project root's `data_paths.json` if
the Data folder moves.

## Run

Open PowerShell in this `Image_Processing` folder. If the packages are not
already installed in the Python environment you use, install them with:

```powershell
python -m pip install -r requirements.txt
```

Run both programs with one command:

```powershell
make
```

On this PC, `make` runs the installed `mingw32-make`. On another Windows
PC, install GNU Make or use `mingw32-make` if that is its command name.
To use a different Python executable, pass its path with
`make PYTHON="C:/path/to/python.exe"`.

The Makefile first runs `main.py`, then calculates values for a 2-row by
4-column grid of eight
regions and saves them in `final result.txt`. Regions are numbered left to
right, top to bottom. The default duty range is 0–100%; use `--min-duty` and
`--max-duty` to set other limits when running the PWM script directly, or
override the Makefile settings:

```powershell
make MIN_DUTY=10 MAX_DUTY=60
```

To run the steps separately, use `python main.py` and
`python pwm_duty_prediction.py --rows 2 --columns 4`. The PWM step reads all
supported images in the configured `result/` folder, including any older
numbered results.
If there are no input images or none can be processed, Make stops before the
PWM step.

`main.py` currently prints its statistics using a 4-by-4 grid by default. The
PWM program divides each saved grayscale image independently, so its
`--rows` and `--columns` settings control the PWM grid. To print matching
2-by-4 statistics, change `ROWS = 2` and `COLUMNS = 4` near the top of
`main.py`.

For each region, the PWM calculation maps average brightness on a 0–255 scale
to the chosen duty range: darker regions produce higher suggested duty.
Hardware calibration and your LED driver limits determine which settings are
appropriate for your experiment.
