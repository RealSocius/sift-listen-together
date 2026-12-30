"""Through a topic of an ntfy server. Both sides only connect outward, and the server can't read along."""
import json
import secrets
import subprocess
import time
from collections import deque
from dataclasses import asdict, replace

from connections.connection import ConnectionFailed, GuestConnection, HostConnection
from connections.encryption import seal, unseal
from connections.invites import KEY_BYTES, TOPIC_BYTES, ServerInvite
from music.song import Song

CURL = ["/usr/bin/curl", "-q", "-sS", "--proto", "=https"]
REQUEST_TIMEOUT_SECONDS = 10
HEARTBEAT_SECONDS = 20
# An ntfy server allows about 60 requests at once and then one every 5 seconds.
SECONDS_BETWEEN_MESSAGES = 2
SECONDS_AFTER_FAILURE = 5
JUMP_SECONDS = 0.75
CLOSE_TRIES = 3
# Hides how long the title is. ntfy takes up to 4096 bytes after the encryption.
PADDED_BYTES = 1024
MAXIMUM_MESSAGE_BYTES = 2900

SILENCE_LIMIT_SECONDS = 60
FIRST_MESSAGE_LIMIT_SECONDS = 30
SECONDS_BETWEEN_CONNECTIONS = 2
MAXIMUM_LINE_BYTES = 30_000
MAXIMUM_AGE_SECONDS = 60
# The server first sends what it has kept, which says nothing about the delay.
KEPT_MESSAGES_SECONDS = 2
PLAUSIBLE_DELAY_SECONDS = (-0.5, 1.5)
MEASURED_DELAYS = 5

UNREACHABLE = "The server can’t be reached"


class ServerHost(HostConnection):
    def __init__(self, server_address):
        self._invite = ServerInvite(server_address, secrets.token_bytes(KEY_BYTES), secrets.token_bytes(TOPIC_BYTES))
        self.invite_code = self._invite.encode()
        self._sequence = 0
        self._song = None
        self._sent_at = 0
        self._send(None)
        if self.problem:
            raise ConnectionFailed(self.problem)

    def publish(self, song):
        if self._is_due(song):
            self._send(song)
        return None

    def close(self):
        for _ in range(CLOSE_TRIES):
            self._send(None, is_ended=True)
            if not self.problem:
                return
            time.sleep(1)

    def _is_due(self, song):
        passed = time.monotonic() - self._sent_at
        if self.problem:
            return passed >= SECONDS_AFTER_FAILURE
        if passed < SECONDS_BETWEEN_MESSAGES:
            return False
        return passed >= HEARTBEAT_SECONDS or self._has_changed(song, passed)

    def _has_changed(self, song, passed):
        if not song or not self._song:
            return song is not self._song
        if song.playing != self._song.playing or not song.is_same_as(self._song):
            return True
        expected_position = self._song.position + (passed if song.playing else 0)
        return abs(song.position - expected_position) > JUMP_SECONDS

    def _send(self, song, is_ended=False):
        self._sequence += 1
        self._song = song
        self._sent_at = time.monotonic()
        message = self._message(song, is_ended)
        is_too_long = len(message) > MAXIMUM_MESSAGE_BYTES
        if is_too_long:
            message = self._message(None, is_ended)
        self.problem = _post(self._invite, seal(self._invite.key, message, self._invite.topic.encode()))
        if is_too_long:
            self.problem = self.problem or "The title of this song is too long to share"

    def _message(self, song, is_ended):
        return json.dumps({
            "sequence": self._sequence, "sent_at": time.time(), "ended": is_ended, "song": asdict(song) if song else None,
        }, ensure_ascii=False).encode().ljust(PADDED_BYTES)


class ServerGuest(GuestConnection):
    def __init__(self, invite):
        self._invite = invite
        self._stream = None
        self._opened_at = None
        self._is_closed = False
        self._last_sequence = 0
        # Together, because another thread reads them.
        self._song_and_time = (None, 0)
        self._delays = deque(maxlen=MEASURED_DELAYS)
        self._started_at = time.monotonic()
        self._received_at = None
        self._stream_problem = None
        self._clock_problem = None
        self._final_reason = None

    @property
    def is_connected(self):
        return self._opened_at is not None and self._received_at is not None

    @property
    def problem(self):
        return self._clock_problem or self._stream_problem

    @property
    def end_reason(self):
        if self._final_reason:
            return self._final_reason
        if self._received_at is None:
            if time.monotonic() - self._started_at > FIRST_MESSAGE_LIMIT_SECONDS:
                return self.problem or "The host doesn’t answer. The session may be over"
            return None
        if time.monotonic() - self._received_at > SILENCE_LIMIT_SECONDS:
            return self.problem or "The connection to the host was lost"
        return None

    def listen(self):
        while not self._is_closed and not self.end_reason:
            self._read_stream()
            time.sleep(SECONDS_BETWEEN_CONNECTIONS)

    def current_song(self):
        song, sent_at = self._song_and_time
        if not song or not self.is_connected:
            return None
        passed = time.time() - sent_at if song.playing else 0
        return replace(song, position=song.position + max(0, passed))

    def close(self):
        self._is_closed = True
        if self._stream:
            self._stream.terminate()

    def _read_stream(self):
        # A server that is silent for longer than its keepalive has gone.
        self._stream = subprocess.Popen(
            [*CURL, "-N", "--connect-timeout", str(REQUEST_TIMEOUT_SECONDS), "--speed-limit", "1", "--speed-time", "50",
             "-w", "\nstatus: %{http_code}\n", "-K", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        try:
            with self._stream.stdin as configuration:
                configuration.write(_configuration(self._invite, "/sse?since=60s").encode())
            for line in _lines(self._stream.stdout):
                self._read_line(line)
        except OSError:
            self._stream_problem = UNREACHABLE
        finally:
            self._opened_at = None
            self._stream.kill()
            self._stream.wait()

    def _read_line(self, line):
        if line.startswith(b"status: "):
            self._read_status(line[8:].strip().decode())
        if not line.startswith(b"data: "):
            return
        try:
            event = json.loads(line[6:])
            if event["event"] == "open":
                self._opened_at = time.monotonic()
                self._stream_problem = None
            elif event["event"] == "message":
                # Anybody who knows the topic can write to it, so most errors here come from strangers.
                self._receive(json.loads(unseal(self._invite.key, event["message"], self._invite.topic.encode())))
        except (ValueError, KeyError, TypeError):
            return

    def _read_status(self, status):
        if status in ("401", "403"):
            self._final_reason = _explain(status)
        self._stream_problem = _explain(status)

    def _receive(self, message):
        if message["sequence"] <= self._last_sequence:
            return
        if message["ended"]:
            self._final_reason = "The host ended the session"
            return
        song = Song.from_host(message["song"]) if message["song"] else None
        delay = time.time() - message["sent_at"]
        if abs(delay) > MAXIMUM_AGE_SECONDS:
            self._clock_problem = "The clocks of both Macs are over a minute apart. Let macOS set the time on both"
            return

        if delay < 0 or time.monotonic() - self._opened_at > KEPT_MESSAGES_SECONDS:
            self._delays.append(delay)
        self._last_sequence = message["sequence"]
        difference = self._clock_difference()
        self._song_and_time = (song, message["sent_at"] + difference)
        self._received_at = time.monotonic()
        self._clock_problem = (
            f"The clocks of both Macs are about {abs(difference):.0f} s apart. Let macOS set the time on both" if difference else None
        )

    def _clock_difference(self):
        """Zero if the delay is normal, because then the clocks are better than any guess."""
        smallest_delay = min(self._delays, default=0)
        earliest, latest = PLAUSIBLE_DELAY_SECONDS
        return 0 if earliest <= smallest_delay <= latest else smallest_delay


def _post(invite, content):
    """Returns the problem, if there is one."""
    try:
        result = subprocess.run(
            [*CURL, "--max-time", str(REQUEST_TIMEOUT_SECONDS), "-o", "/dev/null", "-w", "%{http_code}", "-K", "-"],
            input=_configuration(invite) + f'data = "{content}"\n', capture_output=True, text=True, timeout=REQUEST_TIMEOUT_SECONDS + 5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return UNREACHABLE
    return _explain(result.stdout)


def _configuration(invite, path=""):
    # Not as an argument, which other programs on this Mac could read.
    return f'url = "{invite.server_address}/{invite.topic}{path}"\n'


def _explain(status):
    if status == "200":
        return None
    if status in ("401", "403"):
        return "This server doesn’t allow public topics"
    if status == "429":
        return "The server gets too many requests from this network"
    if status == "000":
        return UNREACHABLE
    return f"The server answered with an error ({status})"


def _lines(stream):
    """Leaves out lines that are too long for a message of the host."""
    is_rest = False
    while line := stream.readline(MAXIMUM_LINE_BYTES):
        is_complete = line.endswith(b"\n")
        if is_complete and not is_rest:
            yield line
        is_rest = not is_complete
