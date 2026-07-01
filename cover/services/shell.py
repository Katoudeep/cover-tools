import shutil
import subprocess
from pathlib import Path


def run(command: list[str], check: bool = True) -> subprocess.CompletedProcess:
    print("\nRunning:")
    print(" ".join(command))

    return subprocess.run(
        command,
        check=check,
    )


def run_capture(command: list[str], check: bool = True) -> str:
    result = subprocess.run(
        command,
        check=check,
        text=True,
        capture_output=True,
    )

    return result.stdout.strip()


def command_exists(command: str) -> bool:
    return shutil.which(command) is not None


def open_finder(path: Path) -> None:
    subprocess.run(
        ["open", str(path)],
        check=False,
    )