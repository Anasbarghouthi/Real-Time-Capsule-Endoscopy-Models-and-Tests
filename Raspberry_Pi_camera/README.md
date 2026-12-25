# Raspberry Pi camera experiments

| Goal | Folder | Where to start |
| --- | --- | --- |
| Test the four LED ring | [illu_exps](illu_exps/README.md) | Copy `illumination_pi.zip` to the Pi, unpack it and follow the bench guide |
| Stream to YOLO with adaptive capture rate | [comm_exps/WIFI](comm_exps/WIFI/README.md) | Start `make` in Laptop_code, then `make test` in Respberry_code |
| Send images over ADALM-Pluto | [comm_exps/PLOTO](comm_exps/PLOTO/README.md) | Read the radio bench guide before connecting the radios |
| Capture timed JPEGs locally | [capture_images.py](capture_images.py) | Run `make setup`, `make check`, then `make test` here on the Pi |

Use one camera experiment at a time. The existing folder spelling `Respberry_code` is retained throughout.
The Wi-Fi polyp detector and the four-LED PWM experiments use separate receivers and models.
