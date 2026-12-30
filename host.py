"""Tells everybody who joined what is playing on this Mac. Runs in the background during a session."""
import hashlib
import hmac
import json
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import asdict
from pathlib import Path

import session
from player import PlayerError
from players import PLAYERS

PORT = 47800
TOKEN_BYTES = 16
MAXIMUM_GUESTS = 10
SECONDS_BETWEEN_UPDATES = 0.5
CONNECTION_TIMEOUT_SECONDS = 5
IDLE_LIMIT_SECONDS = 30 * 60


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


def make_certificate():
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


def local_address():
    # Sends nothing, only asks macOS which address it would use.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]


def share(session_id, player, guests, invite_code):
    last_guest_at = time.monotonic()
    while session.is_active(session_id):
        try:
            song, problem = player.read_song(), None
        except PlayerError as error:
            song, problem = None, str(error)
        current = asdict(song) if song else None
        guest_count = guests.send({"song": current})
        session.write_status(session_id, {
            "role": "host", "invite": invite_code, "guests": guest_count, "song": current, "problem": problem,
        })
        if guest_count:
            last_guest_at = time.monotonic()
        if time.monotonic() - last_guest_at > IDLE_LIMIT_SECONDS:
            session.end(session_id, "Ended because nobody was listening")
        time.sleep(SECONDS_BETWEEN_UPDATES)
    guests.send({"ended": True})


def main(session_id, service):
    context, fingerprint = make_certificate()
    token = secrets.token_bytes(TOKEN_BYTES)
    try:
        address = local_address()
        server = socket.create_server((address, PORT))
    except OSError as error:
        session.end(session_id, f"The session couldn’t start: {error.strerror}")
        return
    guests = Guests(context, token)
    threading.Thread(target=guests.accept, args=(server,), daemon=True).start()
    share(session_id, PLAYERS[service](), guests, session.Invite(address, PORT, fingerprint, token).encode())


if __name__ == "__main__":
    main(*sys.argv[1:])
