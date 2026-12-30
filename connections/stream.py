"""Reads a topic of an ntfy server as long as the session runs."""
import json
import subprocess
import threading
import time

from connections import curl

CONNECT_TIMEOUT_SECONDS = 10
# The server sends something at least every 45 seconds.
SILENCE_LIMIT_SECONDS = 50
FIRST_PAUSE_SECONDS = 2
LONGEST_PAUSE_SECONDS = 30
MAXIMUM_LINE_BYTES = 30_000
# After such a gap, this Mac has slept, and the old connection may never tell that it is dead.
SLEEP_GAP_SECONDS = 10
ALLOWED_CLOCK_ERROR_SECONDS = 5


class TopicStream:
    def __init__(self, url, receive):
        self._url = url
        self._receive = receive
        self._process = None
        self._is_closed = False
        self._status = curl.NO_STATUS
        self._opened_server_time = 0
        self.opened_at = None
        self.is_refused = False
        self.problem = None
        self.clock_problem = None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        threading.Thread(target=self._reconnect_after_sleep, daemon=True).start()

    def close(self):
        self._is_closed = True
        if self._process:
            self._process.terminate()

    def _run(self):
        pause = FIRST_PAUSE_SECONDS
        while not self._is_closed:
            was_open = self._read()
            pause = FIRST_PAUSE_SECONDS if was_open else min(pause * 2, LONGEST_PAUSE_SECONDS)
            time.sleep(pause)

    def _reconnect_after_sleep(self):
        last_look = time.time()
        while not self._is_closed:
            time.sleep(1)
            now = time.time()
            if now - last_look > SLEEP_GAP_SECONDS and self._process:
                self._process.terminate()
            last_look = now

    def _read(self):
        """Returns whether the connection worked before it ended."""
        self._status = curl.NO_STATUS
        self._process = process = subprocess.Popen(
            [*curl.COMMAND, "-N", "--connect-timeout", str(CONNECT_TIMEOUT_SECONDS),
             "--speed-limit", "1", "--speed-time", str(SILENCE_LIMIT_SECONDS), "-w", "\nstatus: %{http_code}\n", "-K", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        with process:
            try:
                with process.stdin as configuration:
                    configuration.write(curl.configuration(self._url).encode())
                for line in _lines(process.stdout):
                    self._read_line(line)
            except OSError:
                process.kill()
        was_open = self.opened_at is not None
        self.opened_at = None
        # Negative if this program ended it.
        if process.returncode >= 0:
            self.problem = curl.explain(process.returncode, self._status)
            self.is_refused = curl.is_refusal(self._status)
        return was_open

    def _read_line(self, line):
        if line.startswith(b"status: "):
            self._status = line[8:].strip().decode()
        if not line.startswith(b"data: "):
            return
        try:
            event = json.loads(line[6:])
            if event["event"] == "open":
                self._open(event["time"])
            elif event["event"] == "message":
                self._receive(event["message"], is_kept=event["time"] <= self._opened_server_time)
        except (ValueError, KeyError, TypeError):
            # Anybody who knows the topic can write to it, so this is most likely from a stranger.
            return

    def _open(self, server_time):
        self._opened_server_time = server_time
        self.opened_at = time.monotonic()
        self.problem = None
        error = abs(time.time() - server_time)
        self.clock_problem = (
            f"The clock of this Mac is about {error:.0f} s off. Let macOS set the time" if error > ALLOWED_CLOCK_ERROR_SECONDS else None
        )


def _lines(stream):
    """Leaves out lines that are too long for a message of this plugin."""
    is_rest = False
    while line := stream.readline(MAXIMUM_LINE_BYTES):
        is_complete = line.endswith(b"\n")
        if is_complete and not is_rest:
            yield line
        is_rest = not is_complete
