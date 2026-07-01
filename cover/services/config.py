import os
import tomllib
from pathlib import Path


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def expand_path(value: str) -> Path:
    return Path(os.path.expanduser(value)).resolve()


def load_config() -> dict:
    config_path = project_root() / "config.toml"

    if not config_path.exists():
        raise FileNotFoundError(f"config.toml not found: {config_path}")

    with config_path.open("rb") as f:
        return tomllib.load(f)


def get_workspace_paths() -> dict:
    config = load_config()
    return {k: expand_path(v) for k, v in config["workspace"].items()}


def get_archive_paths() -> dict:
    config = load_config()
    return {k: expand_path(v) for k, v in config["archive"].items()}


def get_tools() -> dict:
    config = load_config()
    return config.get("tools", {})