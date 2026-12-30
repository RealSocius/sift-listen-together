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
from dataclasses import asdict, replace
from pathlib import Path

from connections.connection import ConnectionFailed, GuestConnection, HostConnection
from connections.invites import TOKEN_BYTES, DirectInvite
from music.song import Song

PORT = 47800
MAXIMUM_GUESTS = 10
CONNECTION_TIMEOUT_SECONDS = 5
# The host is silent while its music app doesn't answer.
SILENCE_LIMIT_SECONDS = 35
RECONNECT_LIMIT_SECONDS = 60
MAXIMUM_LINE_BYTES = 10_000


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

    def publish(self, song):
        return self._guests.send({"song": asdict(song) if song else None})

    def close(self):
        self._guests.send({"ended": True})


class Guests:
    def __init__(self, context, token):
        self._context = context
        self._token = token
        self._connections = []
        self._lock = threading.Lock()

    def accept(self, server):
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=self._welcome, args=(connection,), daemon=True).start()

    def send(self, message):
        """Returns how many guests are still there."""
        line = json.dumps(message).encode() + b"\n"
        with self._lock:
            connections = list(self._connections)
        gone = [connection for connection in connections if not self._deliver(connection, line)]
        with self._lock:
            self._connections = [connection for connection in self._connections if connection not in gone]
            return len(self._connections)

    def _welcome(self, connection):
        connection.settimeout(CONNECTION_TIMEOUT_SECONDS)
        try:
            encrypted = self._context.wrap_socket(connection, server_side=True)
            token = encrypted.recv(TOKEN_BYTES)
        except OSError:
            connection.close()
            return
        with self._lock:
            if hmac.compare_digest(token, self._token) and len(self._connections) < MAXIMUM_GUESTS:
                self._connections.append(encrypted)
                return
        encrypted.close()

    @staticmethod
    def _deliver(connection, line):
        try:
            connection.sendall(line)
            return True
        except OSError:
            connection.close()
            return False


class DirectGuest(GuestConnection):
    def __init__(self, invite):
        self._invite = invite
        self._song = None
        self._received_at = 0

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
