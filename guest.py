"""Plays on this Mac what the host plays. Runs in the background during a session."""
import sys
import threading
import time
from dataclasses import asdict

import session
from connections import open_guest
from music.player import PlayerError, SongNotFound
from music.players import PLAYERS

SECONDS_BETWEEN_CHECKS = 0.5
ALLOWED_DRIFT_SECONDS = 1
SECONDS_BETWEEN_SEEKS = 4
SECONDS_BETWEEN_LOADS = 10
# Not worth loading a song again for what is left of it.
SHORT_REST_SECONDS = 10


class Follower:
    def __init__(self, player):
        self._player = player
        self._song = None
        self._loaded_title = None
        self._failed_song = None
        self._tried_at = float("-inf")
        self._sought_at = float("-inf")
        self.drift = None
        self.problem = None

    def follow(self, song):
        self.drift = None
        if not song:
            return
        if not self._song or not song.is_same_as(self._song):
            if song.playing:
                self._load(song)
            return
        if not self._loaded_title:
            return
        track = self._player.read_song()
        if not track:
            return
        if track.title != self._loaded_title:
            self._return_to(song)
            return
        self._match(track, song)

    def _load(self, song):
        has_just_failed = self._failed_song and song.is_same_as(self._failed_song)
        if has_just_failed and time.monotonic() - self._tried_at < SECONDS_BETWEEN_LOADS:
            return
        self._tried_at = time.monotonic()
        self._failed_song = song
        self.problem = None
        try:
            self._player.load(song)
        except SongNotFound:
            self._skip(song)
            return
        track = self._player.read_song()
        self._song = song
        self._loaded_title = track.title if track else song.title
        self._failed_song = None

    def _skip(self, song):
        self.problem = f"This song wasn’t found in {self._player.service}. You’ll hear the next one"
        self._song = song
        if self._loaded_title:
            self._loaded_title = None
            self._player.pause()

    def _return_to(self, song):
        """After the guest's player went on to another song by itself."""
        has_time_left = song.duration - song.position > SHORT_REST_SECONDS
        if has_time_left and time.monotonic() - self._tried_at > SECONDS_BETWEEN_LOADS:
            self._song = None

    def _match(self, track, song):
        if track.playing != song.playing:
            if song.playing:
                self._player.play()
            else:
                self._player.pause()
            return
        if not song.playing:
            return
        self.drift = track.position - song.position
        is_settled = time.monotonic() - self._sought_at > SECONDS_BETWEEN_SEEKS
        if abs(self.drift) > ALLOWED_DRIFT_SECONDS and is_settled and song.position < song.duration - 1:
            self._player.seek(song.position)
            self._sought_at = time.monotonic()


def main(session_id, service):
    host = open_guest(session.INVITE_FILE.read_text())
    threading.Thread(target=host.listen, daemon=True).start()
    follower = Follower(PLAYERS[service]())
    while session.is_active(session_id):
        song = host.current_song()
        try:
            follower.follow(song)
        except PlayerError as error:
            follower.problem = str(error)
        session.write_status(session_id, {
            "role": "guest", "connected": host.is_connected, "song": asdict(song) if song else None, "drift": follower.drift,
            "problem": follower.problem or host.problem,
        })
        if host.end_reason:
            session.end(session_id, host.end_reason)
        time.sleep(SECONDS_BETWEEN_CHECKS)
    host.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
