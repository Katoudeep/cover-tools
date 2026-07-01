from pathlib import Path


def ensure_dirs(paths: list[Path]) -> None:
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def project_dirs(project_folder: Path) -> list[Path]:
    return [
        project_folder / "01_Source_Audio",
        project_folder / "02_Short_Edit",
        project_folder / "03_Stems",
        project_folder / "04_DAW_Project",
        project_folder / "05_Video",
        project_folder / "06_Exports",
        project_folder / "07_Final",
    ]