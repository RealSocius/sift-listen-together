"""Shares a session through a topic of an ntfy server, which can't read along."""
import secrets
import time

from connections import curl
from connections.connection import ConnectionFailed, HostConnection
from connections.messages import END, LEAVE, REPORT, STATE, HostState, MessageTooLong, Report, open_guest_message, seal_host_message
from connections.presence import Presence
from connections.stream import TopicStream

HEARTBEAT_SECONDS = 20
# An ntfy server allows about 60 requests at once and then one every 5 seconds.
SECONDS_BETWEEN_MESSAGES = 2
SECONDS_AFTER_FAILURE = 5
JUMP_SECONDS = 0.75
CLOSE_TRIES = 3


class ServerHost(HostConnection):
    def __init__(self, room):
        self._room = room
        self._invite = room.invite
        self.invite_code = room.invite.encode()
        # The key outlives a session, so both keep messages of an earlier one apart.
        self._session = secrets.token_hex(8)
        self._started_at = time.time()
        self._sequence = 0
        self._state = HostState(None, 0)
        self._sent_at = 0
        self._sent_to_stream = None
        self._send_problem = None
        self._presence = Presence()
        self._stream = TopicStream(f"{room.invite.topic_url}/sse?since=10m", self._receive)
        self._send(self._state)
        if self._send_problem:
            raise ConnectionFailed(self._send_problem)
        self._stream.start()

    @property
    def problem(self):
        return self._send_problem or self._stream.problem or self._stream.clock_problem

    def publish(self, state):
        if self._is_due(state):
            self._send(state)

    def reports(self):
        return self._presence.reports()

    def close(self, is_invite_replaced):
        self._stream.close()
        for _ in range(CLOSE_TRIES):
            self._send(HostState(None, self._state.song_number), END, invite_replaced=is_invite_replaced)
            if not self._send_problem:
                return
            time.sleep(1)

    def _is_due(self, state):
        passed = time.monotonic() - self._sent_at
        if self._send_problem:
            return passed >= SECONDS_AFTER_FAILURE
        if passed < SECONDS_BETWEEN_MESSAGES:
            return False
        # A server that restarted has forgotten the last message.
        has_new_stream = self._stream.opened_at is not None and self._stream.opened_at != self._sent_to_stream
        return passed >= HEARTBEAT_SECONDS or has_new_stream or self._has_changed(state, passed)

    def _has_changed(self, state, passed):
        song, last_song = state.song, self._state.song
        if state.song_number != self._state.song_number or (song is None) != (last_song is None):
            return True
        if state.notice and state.notice != self._state.notice:
            return True
        if song is None:
            return False
        expected_position = last_song.position + (passed if last_song.playing else 0)
        return song.playing != last_song.playing or abs(song.position - expected_position) > JUMP_SECONDS

    def _send(self, state, kind=STATE, **details):
        self._sequence += 1
        self._state = state
        self._sent_at = time.monotonic()
        self._sent_to_stream = self._stream.opened_at
        header = {
            "kind": kind, "session": self._session, "started_at": self._started_at, "sequence": self._sequence, "sent_at": time.time(),
            "guest_count": len(self.reports()), **details,
        }
        problem = None
        try:
            sealed = seal_host_message(self._room, {**header, **state.to_message()})
        except MessageTooLong:
            problem = "The title of this song is too long to share"
            sealed = seal_host_message(self._room, {**header, **HostState(None, state.song_number).to_message()})
        self._send_problem = curl.request(self._invite.topic_url, content=sealed).problem or problem

    def _receive(self, sealed, is_kept):
        message = open_guest_message(self._invite, sealed)
        if message["session"] != self._session:
            return
        if message["kind"] == REPORT:
            self._presence.update(message["member"], int(message["sequence"]), Report.from_message(message["report"]))
        elif message["kind"] == LEAVE:
            self._presence.update(message["member"], int(message["sequence"]), None)
