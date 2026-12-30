"""Plays on this Mac what the host plays. Runs in the background during a session."""
import hashlib
import hmac
import json
import socket
import ssl
import sys
import threading
import time
from dataclasses import asdict, replace

import session
from player import PlayerError, SongNotFound
from players import PLAYERS
from song import Song

SECONDS_BETWEEN_CHECKS = 0.5
CONNECTION_TIMEOUT_SECONDS = 5
# The host is silent while its music app doesn't answer.
SILENCE_LIMIT_SECONDS = 35
RECONNECT_LIMIT_SECONDS = 60
MAXIMUM_LINE_BYTES = 10_000
ALLOWED_DRIFT_SECONDS = 1
SECONDS_BETWEEN_SEEKS = 4
SECONDS_BETWEEN_LOADS = 10
# Not worth loading a song again for what is left of it.
SHORT_REST_SECONDS = 10


class HostConnection:
    """Keeps the last message of the host, and connects again if the connection breaks."""

    def __init__(self, invite):
        self._invite = invite
        self._song = None
        self._received_at = 0
        self.end_reason = None
        self.is_connected = False

    def listen(self):
        lost_at = time.monotonic()
        was_connected = False
        while not self.end_reason:
            try:
                with self._connect() as connection:
                    self._read(connection)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
            if self.is_connected:
                was_connected = True
                lost_at = time.monotonic()
            self.is_connected = False
            limit = RECONNECT_LIMIT_SECONDS if was_connected else CONNECTION_TIMEOUT_SECONDS
            if not self.end_reason and time.monotonic() - lost_at > limit:
                self.end_reason = "The connection to the host was lost" if was_connected else (
                    "The host can’t be reached. The Wi-Fi or security software may block it, or the session is over"
                )
            time.sleep(1)

    def current_song(self):
        """The host's song with its position by now."""
        song, received_at = self._song, self._received_at
        if not song or not self.is_connected:
            return None
        passed = time.monotonic() - received_at if song.playing else 0
        return replace(song, position=song.position + passed)

    def _connect(self):
        # The host proves itself with the fingerprint in the invite instead of an authority.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        plain = socket.create_connection((self._invite.address, self._invite.port), CONNECTION_TIMEOUT_SECONDS)
        try:
            connection = context.wrap_socket(plain)
        except OSError:
            plain.close()
            raise
        fingerprint = hashlib.sha256(connection.getpeercert(binary_form=True)).digest()
        if not hmac.compare_digest(fingerprint, self._invite.fingerprint):
            connection.close()
            raise ValueError("Not the host from the invite")
        connection.sendall(self._invite.token)
        connection.settimeout(SILENCE_LIMIT_SECONDS)
        return connection

    def _read(self, connection):
        with connection.makefile("rb") as lines:
            while line := lines.readline(MAXIMUM_LINE_BYTES):
                message = json.loads(line)
                if message.get("ended"):
                    self.end_reason = "The host ended the session"
                    return
                self._song = Song.from_host(message["song"]) if message["song"] else None
                self._received_at = time.monotonic()
                self.is_connected = True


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
    host = HostConnection(session.Invite.decode(session.INVITE_FILE.read_text()))
    threading.Thread(target=host.listen, daemon=True).start()
    follower = Follower(PLAYERS[service]())
    while session.is_active(session_id):
        song = host.current_song()
        try:
            follower.follow(song)
        except PlayerError as error:
            follower.problem = str(error)
        session.write_status(session_id, {
            "role": "guest", "connected": host.is_connected, "song": asdict(song) if song else None, "drift": follower.drift, "problem": follower.problem,
        })
        if host.end_reason:
            session.end(session_id, host.end_reason)
        time.sleep(SECONDS_BETWEEN_CHECKS)


if __name__ == "__main__":
    main(*sys.argv[1:])
