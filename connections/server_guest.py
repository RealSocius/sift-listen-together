"""Follows a session through a topic of an ntfy server, which can't read along."""
import threading
import time
from collections import deque
from dataclasses import replace

from connections import curl
from connections.connection import GuestConnection, end_text
from connections.messages import END, LEAVE, NOT_FOUND, PROBLEM, REPORT, SEARCHING, STATE, HostState, open_host_message, seal_guest_message
from connections.presence import MAXIMUM_GUESTS, seconds_between_reports
from connections.stream import TopicStream

# The host sends something every 20 seconds.
SILENCE_LIMIT_SECONDS = 60
RETURN_LIMIT_SECONDS = 15 * 60
MAXIMUM_AGE_SECONDS = 60
# What the server has kept comes at once, and only the last message counts.
SETTLING_SECONDS = 0.5
PLAUSIBLE_DELAY_SECONDS = (-0.5, 1.5)
MEASURED_DELAYS = 5

SECONDS_BETWEEN_CHANGES = 5
FIRST_RETRY_SECONDS = 30
LONGEST_RETRY_SECONDS = 300


class ServerGuest(GuestConnection):
    def __init__(self, invite, wait_seconds, identity):
        self._invite = invite
        self._wait_seconds = wait_seconds
        self._stream = TopicStream(f"{invite.topic_url}/sse?since=10m", self._receive)
        self._reports = ReportSender(invite, identity)
        self._session = None
        self._followed_since = None
        self._last_order = (0, 0)
        # Together, because another thread reads them.
        self._state_and_time = (None, 0)
        self._delays = deque(maxlen=MEASURED_DELAYS)
        self._received_at = None
        self._waits_since = time.monotonic()
        self._difference_problem = None
        self._final_reason = None

    @property
    def was_connected(self):
        return self._received_at is not None

    @property
    def is_connected(self):
        # With the wall clock, because the other one stands still while this Mac sleeps.
        return (
            self.was_connected
            and time.time() - self._received_at < SILENCE_LIMIT_SECONDS
            and time.monotonic() - self._followed_since > SETTLING_SECONDS
        )

    @property
    def problem(self):
        return self._stream.problem or self._stream.clock_problem or self._difference_problem

    @property
    def end_reason(self):
        if self._final_reason:
            return self._final_reason
        if self._stream.is_refused and not self.was_connected:
            return self._stream.problem
        # Doesn't count the time this Mac sleeps.
        if time.monotonic() - self._waits_since > (RETURN_LIMIT_SECONDS if self.was_connected else self._wait_seconds):
            return self.problem or ("The host didn’t come back" if self.was_connected else "The host didn’t start a session")
        return None

    def start(self):
        self._stream.start()
        self._reports.start()

    def current_state(self):
        state, sent_at = self._state_and_time
        if not state or not self.is_connected:
            return None
        if not state.song or not state.song.playing:
            return state
        passed = max(0, time.time() - sent_at)
        return replace(state, song=replace(state.song, position=state.song.position + passed))

    def report(self, report):
        if self.is_connected:
            self._reports.newest = report

    def close(self):
        self._stream.close()
        self._reports.close()

    def _receive(self, sealed, is_kept):
        message = open_host_message(self._invite, sealed)
        # A later session of the host always wins over an earlier one.
        order = (float(message["started_at"]), int(message["sequence"]))
        if message["kind"] not in (STATE, END) or order <= self._last_order:
            return
        if message["kind"] == END and message["session"] == self._session:
            self._end(message.get("invite_replaced") is True, is_kept)
            self._last_order = order
            return

        delay = time.time() - message["sent_at"]
        if abs(delay) > MAXIMUM_AGE_SECONDS:
            # Recorded, or a clock is wrong. Each Mac compares its own with the server's.
            return
        if message["kind"] == END:
            self._last_order = order
            return
        state = HostState.from_message(message)
        # A message that the server has kept says nothing about the delay.
        if delay < 0 or not is_kept:
            self._delays.append(delay)
        difference = self._clock_difference()
        self._difference_problem = (
            f"The clocks of both Macs are about {abs(difference):.0f} s apart. Let macOS set the time on both" if difference else None
        )
        self._last_order = order
        if message["session"] != self._session:
            self._session = message["session"]
            self._followed_since = time.monotonic()
        self._reports.follow(self._session, message.get("guest_count"))
        self._state_and_time = (state, message["sent_at"] + difference)
        self._received_at = time.time()
        self._waits_since = time.monotonic()

    def _end(self, is_invite_replaced, is_kept):
        if not is_kept or self._followed_since < self._stream.opened_at:
            self._final_reason = end_text(is_invite_replaced)
            return
        # It was over before this guest came, so the next one is still to come.
        self._session = None
        self._received_at = None
        self._state_and_time = (None, 0)

    def _clock_difference(self):
        """Zero if the delay is normal, because then the clocks are better than any guess."""
        smallest_delay = min(self._delays, default=0)
        earliest, latest = PLAUSIBLE_DELAY_SECONDS
        return 0 if earliest <= smallest_delay <= latest else smallest_delay


class ReportSender:
    """Sends seldom, because everybody behind the same internet address shares the limit of the server."""

    def __init__(self, invite, identity):
        self._invite = invite
        self._identity = identity
        self._session = None
        self._guest_count = 1
        self._sequence = 0
        self._last = None
        self._has_sent_apart = False
        self._tried_at = float("-inf")
        self._retry_seconds = None
        self._is_closed = False
        self._lock = threading.Lock()
        self.newest = None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def follow(self, session, guest_count):
        if session != self._session:
            self._session = session
            self._last = None
        if isinstance(guest_count, int):
            self._guest_count = max(1, min(MAXIMUM_GUESTS, guest_count))

    def close(self):
        self._is_closed = True
        with self._lock:
            if self._last:
                self._post(LEAVE)

    def _run(self):
        while not self._is_closed:
            with self._lock:
                report = self.newest
                if report and self._session and not self._is_closed and self._is_due(report):
                    self._send(report)
            time.sleep(0.5)

    def _is_due(self, report):
        passed = time.monotonic() - self._tried_at
        if self._retry_seconds:
            return passed >= self._retry_seconds
        if passed < SECONDS_BETWEEN_CHANGES:
            return False
        return passed >= seconds_between_reports(self._guest_count) or self._has_news(report)

    def _has_news(self, report):
        if not self._last or report.apart is not None and not self._has_sent_apart:
            return True
        if report.state == SEARCHING:
            return False
        is_about_new_song = report.song_number != self._last.song_number and report.state in (NOT_FOUND, PROBLEM)
        return report.state != self._last.state or is_about_new_song

    def _send(self, report):
        self._tried_at = time.monotonic()
        if self._post(REPORT, report=report.to_message()).problem:
            self._retry_seconds = min(LONGEST_RETRY_SECONDS, (self._retry_seconds or FIRST_RETRY_SECONDS / 2) * 2)
            return
        self._retry_seconds = None
        self._last = report
        self._has_sent_apart = self._has_sent_apart or report.apart is not None

    def _post(self, kind, **details):
        # By the clock, so that it also grows when this guest leaves and comes back.
        self._sequence = max(self._sequence + 1, time.time_ns() // 1_000_000)
        return curl.request(self._invite.topic_url, content=seal_guest_message(self._invite, self._identity, {
            "kind": kind, "session": self._session, "sequence": self._sequence, "sent_at": time.time(), **details,
        }))
