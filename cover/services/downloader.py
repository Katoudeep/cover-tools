import subprocess
from pathlib import Path


def download_youtube_wav(
    yt_dlp: str,
    url: str,
    output_dir: Path,
    project_name: str,
) -> Path:
    output_template = output_dir / f"{project_name}_SOURCE.%(ext)s"

    command = [
        yt_dlp,
        "-f",
        "251/140/bestaudio",
        "-x",
        "--audio-format",
        "wav",
        "--audio-quality",
        "0",
        "-o",
        str(output_template),
        url,
    ]

    subprocess.run(command, check=True)

    return output_dir / f"{project_name}_SOURCE.wav"