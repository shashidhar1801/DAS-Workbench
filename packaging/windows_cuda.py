"""Keep CUDA runtime discovery inside the extracted app, including worker processes."""
import os
import sys
from pathlib import Path

root = Path(sys._MEIPASS) / "nvidia" / "cu13"
dlls = root / "bin" / "x86_64"
if dlls.is_dir():
    os.environ["CUDA_PATH"] = str(root)
    os.environ["PATH"] = str(dlls) + os.pathsep + os.environ.get("PATH", "")
    sys._das_dll_directory = os.add_dll_directory(str(dlls))

