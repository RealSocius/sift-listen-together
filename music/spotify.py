"""The Spotify app, through its scripting interface and without a login."""
import json
from pathlib import Path

from music import listenbrainz
from music.player import Player, PlayerError, SongNotFound, run
from music.song import SPOTIFY_ID, Song

SCRIPT = Path(__file__).with_name("spotify.js")
TRACK_PREFIX = "spotify:track:"
# Each try can be heard for a moment.
MAXIMUM_TRIES = 4


class Spotify(Player):
    service = "Spotify"
    app_identifier = "com.spotify.client"

    def __init__(self):
        self._found_ids = {}

    def read_song(self):
        return _read(self._ask("read"))

    def load(self, song):
        if song.spotify_id:
            if not self._load_track(song.spotify_id):
                raise SongNotFound
            return
        key = (song.title, song.artist, round(song.duration))
        if key not in self._found_ids:
            self._found_ids[key] = listenbrainz.find_spotify_ids(song)[:MAXIMUM_TRIES]
        spotify_id = self._play_matching(song, self._found_ids[key])
        self._found_ids[key] = [spotify_id] if spotify_id else []
        if not spotify_id:
            raise SongNotFound

    def play(self):
        self._ask("play")

    def pause(self):
        self._ask("pause")

    def seek(self, position):
        self._ask("seek", str(position))

    def play_next(self):
        self._ask("next")

    def _play_matching(self, song, spotify_ids):
        """Other versions of a song have the same name, and only Spotify knows how long they are."""
        for spotify_id in spotify_ids:
            loaded = self._load_track(spotify_id)
            if loaded and song.has_length_of(loaded.duration):
                return spotify_id
        if spotify_ids:
            self.pause()
        return None

    def _load_track(self, spotify_id):
        return _read(self._ask("load", TRACK_PREFIX + spotify_id))

    @staticmethod
    def _ask(*arguments):
        answer = json.loads(run(["/usr/bin/osascript", "-l", "JavaScript", str(SCRIPT), *arguments]))
        if "problem" in answer:
            raise PlayerError(answer["problem"])
        return answer.get("track")


def _read(track):
    if not track:
        return None
    spotify_id = track["uri"].replace(TRACK_PREFIX, "", 1)
    return Song(
        title=track["title"],
        artist=track["artist"],
        album=track["album"],
        duration=track["duration"],
        position=track["position"],
        playing=track["playing"],
        # Local files and podcasts have other addresses.
        spotify_id=spotify_id if SPOTIFY_ID.fullmatch(spotify_id) else None,
    )
