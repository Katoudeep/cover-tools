from pathlib import Path


def ensure_dirs(paths: list[Path]) -> None:
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def song_dirs(song_folder: Path) -> list[Path]:
    return [
        song_folder / "01_Short_Edit",
        song_folder / "02_Stems",
        song_folder / "03_Project",
        song_folder / "04_Exports",
        song_folder / "05_Video",
        song_folder / "06_Final",
    ]