"""Build dist\\GunsOfEschatonToolkit-v<version>.exe and the release zip beside it.

Run with:  .venv\\Scripts\\python.exe build.py
"""
import glob
import hashlib
import os
import subprocess
import sys
import urllib.request
import zipfile

from goe.cheats import UE4SS_SHA256, UE4SS_ZIP
from goe.version import VERSION

ROOT = os.path.dirname(os.path.abspath(__file__))
NAME = f"GunsOfEschatonToolkit-v{VERSION}"
UE4SS_URL = "https://github.com/UE4SS-RE/RE-UE4SS/releases/download/experimental/" + os.path.basename(UE4SS_ZIP)


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest().upper()


def fetch_vendor():
    """UE4SS and pyooz are not kept in the repository."""
    vendor = os.path.join(ROOT, "vendor")
    os.makedirs(vendor, exist_ok=True)
    if not os.path.isfile(UE4SS_ZIP):
        print("Downloading UE4SS...")
        urllib.request.urlretrieve(UE4SS_URL, UE4SS_ZIP)
    if sha256(UE4SS_ZIP) != UE4SS_SHA256:
        sys.exit("The UE4SS zip in vendor/ does not match the expected checksum.")
    ooz = os.path.join(vendor, "pyooz")
    if not os.path.isdir(ooz):
        wheels = os.path.join(vendor, "wheels")
        subprocess.run([sys.executable, "-m", "pip", "download", "pyooz==0.0.8", "--no-deps",
                        "--only-binary=:all:", "-d", wheels], check=True)
        with zipfile.ZipFile(glob.glob(os.path.join(wheels, "pyooz-*.whl"))[0]) as z:
            z.extractall(ooz)


def build_exe():
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
                    "--name", NAME, "--add-data", "ui;ui", "--add-data", "goe\\cheatmod;goe\\cheatmod",
                    "--add-data", "vendor\\" + os.path.basename(UE4SS_ZIP) + ";vendor",
                    "--add-data", "LICENSE;.", "--add-data", "THIRD_PARTY.md;.",
                    "--paths", "vendor\\pyooz", "--hidden-import", "ooz",
                    "--collect-all", "webview", "--hidden-import", "clr", "app.py"], cwd=ROOT, check=True)


def pack():
    out = os.path.join(ROOT, "dist", f"Guns-of-Eschaton-Toolkit-v{VERSION}.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(ROOT, "dist", NAME + ".exe"), NAME + ".exe")
        for extra in ("LICENSE", "THIRD_PARTY.md", "README.md"):
            z.write(os.path.join(ROOT, extra), extra)
    print("Release:", out)


if __name__ == "__main__":
    fetch_vendor()
    build_exe()
    pack()
