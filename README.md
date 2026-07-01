# Cover

Personal CLI to automate my cover production workflow.

Author: Jaime Castellanos

---

# Philosophy

This project is built around a very simple idea.

The MacBook SSD is my WORKSPACE.

The external HDD is my ARCHIVE.

Only one project should be active at a time.

Workflow:

YouTube / CD
        ↓
cover new
        ↓
Logic / Ableton
        ↓
UVR
        ↓
Recording
        ↓
Mix
        ↓
Video
        ↓
cover finish
        ↓
ReadyToArchive
        ↓
External HDD

---

# Project Structure

Workspace

~/Music/CoverProjects

```
Active/
SourceAudio/
    YouTube_Rips/
    CD_Rips/
Templates/
TempExports/
ReadyToArchive/
```

Archive

```
TOSHIBA EXT

Music_Cover_Projects

Songs/
05_Final_Exports/
07_Archive/
```

---

# Commands

## Verify environment

```bash
cover doctor
```

Checks:

- Python
- yt-dlp
- ffmpeg
- Workspace
- Archive

---

## Start a new project

Interactive

```bash
cover new
```

Direct

```bash
cover new \
-n heykids \
-u "https://www.youtube.com/watch?v=IHaUGQVrBa8"
```

Creates:

```
Active/heykids

01_Source_Audio
02_Short_Edit
03_Stems
04_DAW_Project
05_Video
06_Exports
07_Final
```

Downloads

```
SourceAudio/
YouTube_Rips/
heykids_SOURCE.wav
```

---

## Finish a project

Simulation

```bash
cover finish -n heykids
```

Creates

```
ReadyToArchive/

heykids_YYYYMMDD_HHMM.zip
```

Does NOT delete the project.

---

Delete active project after verification

```bash
cover finish \
-n heykids \
--delete-active
```

---

# Daily Workflow

Morning

```
cover doctor
```

↓

```
cover new
```

↓

Open Logic

↓

Import

SOURCE.wav

↓

Create SHORT MASTER

↓

UVR

↓

Record

↓

Mix

↓

Video

↓

Export

↓

cover finish

↓

Move ZIP to HDD

Done.

---

# yt-dlp

Download WAV

```bash
yt-dlp \
-f 251/140/bestaudio \
-x \
--audio-format wav \
-o "%(title)s.%(ext)s" \
URL
```

List formats

```bash
yt-dlp -F URL
```

Update

```bash
yt-dlp -U
```

---

# ffmpeg

Convert

```bash
ffmpeg \
-i input.wav \
output.mp3
```

Normalize

```bash
ffmpeg \
-i input.wav \
-filter:a loudnorm \
output.wav
```

---

# Git

Current status

```bash
git status
```

Commit

```bash
git add .

git commit -m "Describe changes"
```

Push

```bash
git push
```

---

# Python

Activate

```bash
source .venv/bin/activate
```

Install project

```bash
uv pip install -e .
```

---

# Useful folders

Workspace

```
~/Music/CoverProjects
```

Project

```
~/Music/CoverProjects/Active
```

Ready To Archive

```
~/Music/CoverProjects/ReadyToArchive
```

Project Source Audio

```
~/Music/CoverProjects/SourceAudio
```

---

# TODO

## v0.2

- [ ] cover finish
    - verify zip integrity
    - optional delete
    - move automatically to HDD when connected

- [ ] cover archive
    - detect HDD
    - move ZIP automatically
    - verify copy
    - delete local ZIP after verification

- [ ] cover doctor
    - show Python version
    - show yt-dlp version
    - show ffmpeg version
    - show free SSD space
    - detect HDD mounted

- [ ] cover new
    - Artist field
    - Song field
    - Auto folder naming
    - Copy source into project
    - Create Logic template

- [ ] Logic integration

- [ ] UVR integration

- [ ] DaVinci integration

- [ ] Automatic thumbnail folder

- [ ] Automatic YouTube upload package

---

# Long-term Vision

The goal is to automate the entire cover workflow.

Eventually a complete production should require only:

```
cover new

↓

Music Production

↓

cover finish

↓

cover archive
```

Everything else should be automated.