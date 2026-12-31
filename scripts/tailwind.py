"""Download the Tailwind standalone CLI once, then build. Pass --watch while developing."""
import platform
import subprocess
import sys
import urllib.request
from pathlib import Path

VERSION = "v4.1.11"
system = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}[platform.system()]
arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
ext = ".exe" if system == "windows" else ""
binary = Path("bin") / f"tailwindcss{ext}"
if not binary.exists():
    binary.parent.mkdir(exist_ok=True)
    url = f"https://github.com/tailwindlabs/tailwindcss/releases/download/{VERSION}/tailwindcss-{system}-{arch}{ext}"
    urllib.request.urlretrieve(url, binary)
    binary.chmod(0o755)
args = [str(binary), "-i", "assets/app.css", "-o", "static/css/app.css"]
sys.exit(subprocess.call(args + (sys.argv[1:] or ["--minify"])))
