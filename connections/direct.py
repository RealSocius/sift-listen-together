"""Straight from the host's Mac to the guests in the same Wi-Fi."""
import hashlib
import hmac
import json
import secrets
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path

from connections.connection import ConnectionFailed, GuestConnection, HostConnection, end_text
from connections.invites import TOKEN_BYTES, DirectInvite
from connections.messages import SEARCHING, HostState, Report

PORT = 47800
MAXIMUM_GUESTS = 10
CONNECTION_TIMEOUT_SECONDS = 5
# The host is silent while its music app doesn't answer.
SILENCE_LIMIT_SECONDS = 35
RETURN_LIMIT_SECONDS = 15 * 60
MAXIMUM_LINE_BYTES = 10_000
MAXIMUM_RECEIVED_BYTES = 100_000


class DirectHost(HostConnection):
    def __init__(self):
        context, fingerprint = _make_certificate()
        token = secrets.token_bytes(TOKEN_BYTES)
        try:
            address = _local_address()
            server = socket.create_server((address, PORT))
        except OSError as error:
            raise ConnectionFailed(f"The session couldn’t start: {error.strerror}") from error
        self.invite_code = DirectInvite(address, PORT, fingerprint, token).encode()
        self._guests = Guests(context, token)
        threading.Thread(target=self._guests.accept, args=(server,), daemon=True).start()

    def publish(self, state):
        self._guests.send(state.to_message())

    def reports(self):
        return self._guests.reports()

    def close(self, is_invite_replaced):
        self._guests.send({"ended": True})


class Guests:
    def __init__(self, context, token):
        self._context = context
        self._token = token
        self._guests = []
        self._lock = threading.Lock()

    def accept(self, server):
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=self._welcome, args=(connection,), daemon=True).start()

    def send(self, message):
        line = json.dumps(message).encode() + b"\n"
        with self._lock:
            guests = list(self._guests)
        gone = [guest for guest in guests if not guest.exchange(line)]
        with self._lock:
            self._guests = [guest for guest in self._guests if guest not in gone]

    def reports(self):
        with self._lock:
            return [guest.report for guest in self._guests]

    def _welcome(self, connection):
        connection.settimeout(CONNECTION_TIMEOUT_SECONDS)
        try:
            encrypted = self._context.wrap_socket(connection, server_side=True)
            token = encrypted.recv(TOKEN_BYTES)
        except OSError:
            connection.close()
            return
        with self._lock:
            if hmac.compare_digest(token, self._token) and len(self._guests) < MAXIMUM_GUESTS:
                self._guests.append(ConnectedGuest(encrypted))
                return
        encrypted.close()


class ConnectedGuest:
    def __init__(self, connection):
        self._connection = connection
        self._received = b""
        self.report = Report("Guest", "", SEARCHING, 0)

    def exchange(self, line):
        """Sends the line and takes what the guest has sent. Returns whether the guest is still there."""
        try:
            self._connection.settimeout(CONNECTION_TIMEOUT_SECONDS)
            self._connection.sendall(line)
            self._receive()
            return True
        except Exception:
            # A guest can send anything, and that must not end the session for the others.
            self._connection.close()
            return False

    def _receive(self):
        self._connection.settimeout(0)
        while True:
            try:
                content = self._connection.recv(MAXIMUM_LINE_BYTES)
            except (ssl.SSLWantReadError, BlockingIOError):
                break
            if not content:
                raise ConnectionError("The guest has left")
            self._received += content
            if len(self._received) > MAXIMUM_RECEIVED_BYTES:
                raise ValueError("Too much at once")
        *lines, self._received = self._received.split(b"\n")
        if lines:
            self.report = Report.from_message(json.loads(lines[-1]))


class DirectGuest(GuestConnection):
    def __init__(self, invite):
        self._invite = invite
        self._state_and_time = (None, 0)
        self._newest_report = None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def current_state(self):
        state, received_at = self._state_and_time
        if not state or not self.is_connected:
            return None
        if not state.song or not state.song.playing:
            return state
        return replace(state, song=replace(state.song, position=state.song.position + time.monotonic() - received_at))

    def report(self, report):
        self._newest_report = report

    def _run(self):
        lost_at = time.monotonic()
        while not self.end_reason:
            try:
                with self._connect() as connection:
                    self._exchange(connection)
            except Exception:
                # Also after an answer that makes no sense, it tries again.
                pass
            if self.is_connected:
                lost_at = time.monotonic()
            self.is_connected = False
            limit = RETURN_LIMIT_SECONDS if self.was_connected else CONNECTION_TIMEOUT_SECONDS
            if not self.end_reason and time.monotonic() - lost_at > limit:
                self.end_reason = "The host didn’t come back" if self.was_connected else (
                    "The host can’t be reached. The Wi-Fi or security software may block it, or the session is over"
                )
            time.sleep(1)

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

    def _exchange(self, connection):
        with connection.makefile("rb") as lines:
            while line := lines.readline(MAXIMUM_LINE_BYTES):
                message = json.loads(line)
                if message.get("ended"):
                    self.end_reason = end_text(is_invite_replaced=False)
                    return
                self._state_and_time = (HostState.from_message(message), time.monotonic())
                self.is_connected = self.was_connected = True
                if self._newest_report:
                    connection.sendall(json.dumps(self._newest_report.to_message()).encode() + b"\n")


def _make_certificate():
    """Returns a TLS context and the fingerprint guests check. The key only stays in memory."""
    with tempfile.TemporaryDirectory() as folder:
        key_file, certificate_file = Path(folder, "key.pem"), Path(folder, "certificate.pem")
        subprocess.run(
            ["/usr/bin/openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
             "-subj", "/CN=listen-together", "-keyout", key_file, "-out", certificate_file],
            check=True, capture_output=True,
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certificate_file, key_file)
        certificate = ssl.PEM_cert_to_DER_cert(certificate_file.read_text())
    return context, hashlib.sha256(certificate).digest()


def _local_address():
    # Sends nothing, only asks macOS which address it would use.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]
