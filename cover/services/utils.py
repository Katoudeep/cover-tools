import subprocess
from pathlib import Path


def open_finder(path: Path) -> None:
    subprocess.run(["open", str(path)], check=False)


def command_exists(command: str) -> bool:
    result = subprocess.run(
        ["which", command],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0