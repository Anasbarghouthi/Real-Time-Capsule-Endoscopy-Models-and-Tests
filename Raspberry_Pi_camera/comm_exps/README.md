# Camera communication experiments

- [WIFI](WIFI/README.md) pairs the laptop and camera over a local network. The laptop runs YOLO and can request up to 10 fps.
- [PLOTO](PLOTO/README.md) transfers JPEGs over the two Pluto radios. Read the bench setup before using the transmitter.

Both experiments have separate `Laptop_code` and `Respberry_code` Makefiles. Run `make help` in the role folder.
For brightness feedback use [illu_exps](../illu_exps/README.md).
