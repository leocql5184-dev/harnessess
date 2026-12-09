"""Record a live WinForms fixture. Requires Windows .NET Framework and Pillow."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image


def record(destination):
    destination.mkdir(parents=True, exist_ok=True)
    for version in ("before","after"):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
            program = folder/"RetryWindow.exe"
            source = Path(__file__).parent/"fixtures/RetryWindow.cs"
            subprocess.run([str(compiler),"/nologo","/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll",
                            "/out:"+str(program),str(source)],check=True)
            subprocess.run([str(program),str(folder),version],check=True)
            frames = []
            for path in sorted(folder.glob("frame-*.png")):
                with Image.open(path) as image:
                    frames.append(image.convert("RGB"))
            if frames[0].tobytes() == frames[-1].tobytes():
                raise ValueError("the live window capture did not show the persisted change")
            timestamps = json.loads((folder/"timestamps.json").read_text())
            durations = [max(10,b-a) for a,b in zip(timestamps,timestamps[1:])] + [700]
            shutil.copyfile(path,destination/f"desktop-{version}.png")
            frames[0].save(destination/f"desktop-{version}.gif",save_all=True,append_images=frames[1:],
                           duration=durations,loop=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    record(parser.parse_args().out)
