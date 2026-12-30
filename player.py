"""Reads and controls the YouTube Music app of Google Chrome on this Mac."""
import json
import re
import subprocess
from pathlib import Path

MEDIA_CONTROL = "/opt/homebrew/bin/media-control"
APP_IDENTIFIER = "com.google.Chrome.app.cinhimbnkkaeohfgghhklpknlkffjgod"
PLUGINS_FOLDER = Path(__file__).resolve().parent.parent
SONG_ID = re.compile(r"[\w-]{11}", re.ASCII)
SAME_SONG_SECONDS = 3


class PlayerError(Exception):
    pass


def missing_requirement():
    if not Path(MEDIA_CONTROL).exists():
        return "Install media-control first: brew install media-control"
    if not _youtube_music_script():
        return "Add the YouTube Music plugin first"
    return None


def read_track():
    tracks = json.loads(_run([MEDIA_CONTROL, "get", "--now", "--no-artwork", f"--bundle-id={APP_IDENTIFIER}"]))
    return tracks[0] if tracks else None


def play():
    _control("play")


def pause():
    _control("pause")


def seek(position):
    _control("seek", str(max(0, position)))


def find_song_id(track):
    songs = _search(f"{track['title']} {track.get('artist') or ''}")
    return next((song["id"] for song in songs if _is_same_song(song, track)), None)


def play_song(song_id):
    answer = _ask_youtube_music("play", song_id)
    message = answer.get("message", {})
    if message.get("style") != "success":
        raise PlayerError(message.get("text", "The song couldn’t be played"))


def _is_same_song(song, track):
    has_same_length = abs(song["seconds"] - track["duration"]) <= SAME_SONG_SECONDS
    return has_same_length and _plain_title(song["title"]) == _plain_title(track["title"])


def _plain_title(title):
    """Without additions such as “(feat. …)”, which differ between places."""
    return title.split(" (")[0].strip().casefold()


def _search(query):
    answer = _ask_youtube_music("find", values={"query": query})
    if "view" not in answer:
        raise PlayerError(answer.get("message", {}).get("text", "YouTube Music couldn’t be searched"))
    items = [item for section in answer["view"]["sections"] for item in section["items"]]
    return [_read_song(item) for item in items]


def _read_song(item):
    first_line = item["lines"][0]
    seconds = 0
    for part in first_line["right"][0]["text"].split(":"):
        seconds = seconds * 60 + int(part or 0)
    return {"id": item["id"], "title": first_line["left"][0]["text"], "seconds": seconds}


def _control(*command):
    # macOS sends controls to whichever app played last, so never to another one.
    last_played = json.loads(_run([MEDIA_CONTROL, "get", "--no-artwork"]))
    if last_played and last_played["bundleIdentifier"] == APP_IDENTIFIER:
        _run([MEDIA_CONTROL, *command])


def _youtube_music_script():
    # The folder has the name of the repository if Sift installed it.
    return next(PLUGINS_FOLDER.glob("*/youtube-music.js"), None)


def _ask_youtube_music(*arguments, values=None):
    script = _youtube_music_script()
    if not script:
        raise PlayerError("The YouTube Music plugin is missing")
    # Without SIFT_DATA, it leaves out the covers nobody would see.
    command = ["/usr/bin/env", "-u", "SIFT_DATA", "/usr/bin/osascript", "-l", "JavaScript", str(script), "player", *arguments]
    return json.loads(_run(command, json.dumps({"values": values or {}})))


def _run(command, standard_input=""):
    try:
        result = subprocess.run(command, input=standard_input, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise PlayerError(f"{Path(command[0]).name} didn’t answer") from error
    if result.returncode != 0:
        raise PlayerError(f"{Path(command[0]).name} failed")
    return result.stdout
