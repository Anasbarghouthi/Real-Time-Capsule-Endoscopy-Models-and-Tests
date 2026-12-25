"""Build the Pi-only kit from an explicit list. Exclude sessions and environments."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

here = Path(__file__).resolve().parent
files = [Path("README.md")]
files.extend(Path("shared") / name for name in
             ("pi.mk","experiment.py","link.py","control.py","board.py","tiny_pwm.npz","features.py"))
for mode in ("Ras","Ras_AI","Ras_PC","Ras_PC_AI"):
    files.extend(Path(mode)/"Respberry_code"/name for name in ("Makefile","Run commands.txt"))
dest = here / "illumination_pi.zip"
with ZipFile(dest.with_suffix(".tmp"),"w",compression=ZIP_DEFLATED) as z:
    for f in files:
        z.write(here / f, (Path("illu_exps") / f).as_posix())
with ZipFile(dest.with_suffix(".tmp")) as z:
    if z.testzip() or len(z.namelist()) != len(files):
        raise RuntimeError("Package verification failed")
dest.with_suffix(".tmp").replace(dest)
print("Pi kit verified",dest)
