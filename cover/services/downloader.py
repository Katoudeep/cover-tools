import subprocess
import tempfile
from pathlib import Path


def download_youtube_wav(
    yt_dlp: str,
    url: str,
    output_dir: Path,
    project_name: str,
) -> Path:
    # An empty folder: yt-dlp keeps an existing WAV of the same name, even for another video.
    with tempfile.TemporaryDirectory(prefix=".download-", dir=output_dir) as directory:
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
            str(Path(directory) / "source.%(ext)s"),
            url,
        ]

        subprocess.run(command, check=True)

        return (Path(directory) / "source.wav").replace(output_dir / f"{project_name}_SOURCE.wav")
