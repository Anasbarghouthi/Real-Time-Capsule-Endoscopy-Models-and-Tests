# Pi capture checklist for polyp_v4

Copy the entire `pi_capture` directory to Raspberry Pi OS and open a terminal
in that folder. Use the project camera, lens, enclosure and LEDs. Use only the
3D-printed track, props and bench controls. Close other camera programs.

Run `make setup` once, then `make run SETUP=1`. Repeat with 2 through 5,
changing the physical setup each time. Run `make check` at the end. If you
prefer Python, the equivalent first-run commands are below.

```bash
sudo apt install -y python3-picamera2 python3-pil
rpicam-hello --list-cameras
python3 collect.py --plan
python3 collect.py --setup 1
```

The script prompts before each clip and waits two seconds. Move the camera
continuously during capture. Record at a fixed target of 10 fps, 640 × 480,
JPEG quality 85. The Wi-Fi AI controller stays off during these recordings.
Save the complete sequences and timing logs, including blurry frames.

| Condition | Per setup | Five setups | How to record |
| --- | ---: | ---: | --- |
| Empty track, even light | 80 | 400 | Follow bends, folds, seams and ridges |
| Shadow and glare together | 80 | 400 | Darken one side and create a reflection on the other |
| Moving glare | 60 | 300 | Change angle to move highlights across the frame |
| Dim light | 40 | 200 | Reduce LED output with the surface still visible |
| Bright light | 40 | 200 | Include partially saturated highlights |
| Motion and focus | 40 | 200 | Vary distance and speed, include a short stop |
| Smooth surfaces and distractors | 40 | 200 | Show orange, red and pink props, seams and circular reflections |
| Raised artificial targets | 60 | 300 | Pass small and large mock bumps at several angles |
| **Total** | **440** | **2,200** | **40 clips, 220 seconds of recording** |

## Five independent setups

Change the physical layout or track segment, starting position, route and
camera orientation between setups. Record the same eight conditions each time.
Prefer a new track assembly or recording day for the validation and test setups.
Use a small written log of the LED settings and anything that changed.

- Setups 1–3 are for development. Try a straight segment, then a curved
  segment and then an off-center approach.
- Setup 4 is for validation. Reserve a different layout and lighting geometry.
- Setup 5 is the final bench test. Keep it out of model and threshold selection.

Run `python3 collect.py --setup 2` and repeat with 3, 4 and 5. Enter **q**
to pause between clips. Repeating a setup skips completed clips.
Copy the entire `pi_sessions` folder back to the laptop. Only use clip
directories with `complete.txt`. Preserve the originals.

Run `python3 collect.py --check --setup 1` after the first setup. The check
decodes all 440 JPEGs, checks dimensions and timing and prints achieved fps.
After setup 5, run `python3 collect.py --check` to check all 2,200 images.
Rerun any incomplete setup to capture its missing clips in new directories.
The original folders remain intact.

## Review before importing

These are raw observations, not 2,200 independent training images. Select
visually different frames only from development recordings. Keep the artificial
targets in a separate bench evaluation. Never label them as human polyps.
Review backgrounds before assigning empty labels. Mark unreadable and uncertain
frames unknown. Keep all clips from the same setup in one split and reuse a
single session ID for that setup. Use [the intake guide](../data/README.md)
and [the V4 build record](../reports/polyp_v4/README.md) on the laptop.
