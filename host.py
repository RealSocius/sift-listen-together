"""Tells everybody who joined what is playing on this Mac. Runs in the background during a session."""
import sys
import time
from dataclasses import asdict

import session
import settings
from connections import open_host
from connections.connection import ConnectionFailed
from music.player import PlayerError
from music.players import PLAYERS

SECONDS_BETWEEN_UPDATES = 0.5
IDLE_LIMIT_SECONDS = 30 * 60


def share(session_id, player, connection):
    last_used_at = time.monotonic()
    while session.is_active(session_id):
        try:
            song, problem = player.read_song(), None
        except PlayerError as error:
            song, problem = None, str(error)
        guest_count = connection.publish(song)
        session.write_status(session_id, {
            "role": "host", "invite": connection.invite_code, "guests": guest_count,
            "song": asdict(song) if song else None, "problem": problem or connection.problem,
        })
        # Through a server, nobody knows whether there are guests.
        is_used = bool(song and song.playing) if guest_count is None else guest_count > 0
        if is_used:
            last_used_at = time.monotonic()
        if time.monotonic() - last_used_at > IDLE_LIMIT_SECONDS:
            session.end(session_id, "Ended because nobody was listening")
        time.sleep(SECONDS_BETWEEN_UPDATES)
    connection.close()


def main(session_id, service):
    try:
        connection = open_host(settings.read_server())
    except ConnectionFailed as error:
        session.end(session_id, str(error))
        return
    share(session_id, PLAYERS[service](), connection)


if __name__ == "__main__":
    main(*sys.argv[1:])
