import shutil
import subprocess
from pathlib import Path


def open_finder(path: Path) -> None:
    subprocess.run(["open", str(path)], check=False)


def command_exists(command: str) -> bool:
    return shutil.which(command) is not None