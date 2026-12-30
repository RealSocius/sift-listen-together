"""The YouTube Music app of Google Chrome, through media-control and the YouTube Music plugin."""
import json
from pathlib import Path

from music.player import Player, PlayerError, SongNotFound, run
from music.song import Song, plain_title

MEDIA_CONTROL = "/opt/homebrew/bin/media-control"
PLUGINS_FOLDER = Path(__file__).resolve().parent.parent.parent


class YouTubeMusic(Player):
    service = "YouTube Music"
    app_identifier = "com.google.Chrome.app.cinhimbnkkaeohfgghhklpknlkffjgod"

    def __init__(self):
        self._found_ids = {}

    def missing_requirement(self):
        if not Path(MEDIA_CONTROL).exists():
            return "Install media-control first: brew install media-control"
        if not _plugin_script():
            return "Add the YouTube Music plugin first"
        return None

    def read_song(self):
        tracks = json.loads(run([MEDIA_CONTROL, "get", "--now", "--no-artwork", f"--bundle-id={self.app_identifier}"]))
        track = tracks[0] if tracks else {}
        if not track.get("title") or not track.get("duration"):
            return None
        return Song(
            title=track["title"],
            artist=track.get("artist") or "",
            album=track.get("album") or "",
            duration=track["duration"],
            position=track.get("elapsedTimeNow") or 0,
            playing=track["playing"],
        )

    def load(self, song):
        key = (song.title, song.artist, round(song.duration))
        if key not in self._found_ids:
            self._found_ids[key] = _find_id(song)
        if not self._found_ids[key]:
            raise SongNotFound
        message = _ask_plugin("play", self._found_ids[key]).get("message", {})
        if message.get("style") != "success":
            raise PlayerError(message.get("text", "The song couldn’t be played"))

    def play(self):
        self._control("play")

    def pause(self):
        self._control("pause")

    def seek(self, position):
        self._control("seek", str(position))

    def play_next(self):
        self._control("next-track")

    def _control(self, *command):
        # macOS sends controls to whichever app played last, so never to another one.
        last_played = json.loads(run([MEDIA_CONTROL, "get", "--no-artwork"]))
        if last_played and last_played["bundleIdentifier"] == self.app_identifier:
            run([MEDIA_CONTROL, *command])


def _find_id(song):
    answer = _ask_plugin("find", values={"query": f"{song.title} {song.artist}"})
    if "view" not in answer:
        raise PlayerError(answer.get("message", {}).get("text", "YouTube Music couldn’t be searched"))
    items = [item for section in answer["view"]["sections"] for item in section["items"]]
    return next((item["id"] for item in items if _is_same_song(item, song)), None)


def _is_same_song(item, song):
    first_line = item["lines"][0]
    title = first_line["left"][0]["text"]
    return song.has_length_of(_seconds(first_line["right"][0]["text"])) and _letters(plain_title(title)) == _letters(song.plain_title)


def _letters(title):
    """Services write apostrophes and other signs differently."""
    return "".join(filter(str.isalnum, title)).casefold() or title


def _seconds(clock):
    seconds = 0
    for part in clock.split(":"):
        seconds = seconds * 60 + int(part or 0)
    return seconds


def _plugin_script():
    # The folder has the name of the repository if Sift installed it.
    return next(PLUGINS_FOLDER.glob("*/youtube-music.js"), None)


def _ask_plugin(*arguments, values=None):
    script = _plugin_script()
    if not script:
        raise PlayerError("The YouTube Music plugin is missing")
    # Without SIFT_DATA, it leaves out the covers nobody would see.
    command = ["/usr/bin/env", "-u", "SIFT_DATA", "/usr/bin/osascript", "-l", "JavaScript", str(script), "player", *arguments]
    return json.loads(run(command, json.dumps({"values": values or {}})))
