"""Plays on this Mac what the host plays. Runs in the background during a session."""
import sys
import time
from dataclasses import asdict

import session
import settings
from connections import open_guest
from connections.messages import NOT_FOUND, PLAYING, PROBLEM, SEARCHING, Report
from identity import own_identity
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
        self._corrections = 0
        self.drift = None
        self.problem = None

    def state(self, song):
        """How it goes with this song of the host."""
        if self._song and song.is_same_as(self._song):
            return PLAYING if self._loaded_title else NOT_FOUND
        has_failed = self._failed_song and song.is_same_as(self._failed_song)
        return PROBLEM if has_failed else SEARCHING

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
        self._corrections = 0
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
        drift = track.position - song.position
        if abs(drift) <= ALLOWED_DRIFT_SECONDS or song.position >= song.duration - 1:
            self.drift = drift
            self._corrections = 0
            return
        # Before the first correction takes effect, the distance is out of date in a moment.
        self.drift = drift if self._corrections > 1 else None
        if time.monotonic() - self._sought_at > SECONDS_BETWEEN_SEEKS:
            self._player.seek(song.position)
            self._sought_at = time.monotonic()
            self._corrections += 1


def main(session_id, service, wait_seconds):
    host = open_guest(session.INVITE_FILE.read_text(), int(wait_seconds), own_identity())
    host.start()
    follower = Follower(PLAYERS[service]())
    name = settings.read()["name"]
    while session.is_active(session_id):
        state = host.current_state()
        song = state.song if state else None
        try:
            follower.follow(song)
        except PlayerError as error:
            follower.problem = str(error)
        if state:
            follower_state = follower.state(song) if song else SEARCHING
            host.report(Report(name, service, follower_state, state.song_number, follower.drift))
        session.write_status(session_id, {
            "role": "guest", "service": service, "connected": host.is_connected, "was_connected": host.was_connected,
            "song": asdict(song) if song else None, "drift": follower.drift,
            "problem": follower.problem or host.problem, "notice": state.notice if state else None,
        })
        if host.end_reason:
            session.end(session_id, "guest", host.end_reason)
        time.sleep(SECONDS_BETWEEN_CHECKS)
    host.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
