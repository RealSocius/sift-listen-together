"""Tells everybody who joined what is playing on this Mac. Runs in the background during a session."""
import sys
import time
from dataclasses import asdict

import rooms
import session
import settings
from connections import open_host
from connections.connection import ConnectionFailed
from connections.messages import HostState
from music.player import PlayerError
from music.players import PLAYERS
from skipper import Skipper

SECONDS_BETWEEN_UPDATES = 0.5
IDLE_LIMIT_SECONDS = 30 * 60


class SongCounter:
    def __init__(self):
        self._last_song = None
        self.number = 0

    def count(self, song):
        if song and not (self._last_song and song.is_same_as(self._last_song)):
            self._last_song = song
            self.number += 1


def share(session_id, player, connection):
    counter = SongCounter()
    skipper = Skipper(player)
    last_guest_at = time.monotonic()
    while session.is_active(session_id):
        skips_missing_songs = settings.read()["skips_missing_songs"]
        reports = connection.reports()
        song, problem = None, None
        try:
            song = player.read_song()
            counter.count(song)
            skipper.update(song, counter.number, reports, skips_missing_songs)
        except PlayerError as error:
            problem = str(error)
        connection.publish(HostState(song, counter.number, skipper.notice))
        session.write_status(session_id, {
            "role": "host", "service": player.service, "invite": connection.invite_code,
            "guests": [asdict(report) for report in reports], "song": asdict(song) if song else None,
            "problem": problem or connection.problem or skipper.problem, "notice": skipper.notice,
        })
        if reports:
            last_guest_at = time.monotonic()
        if time.monotonic() - last_guest_at > IDLE_LIMIT_SECONDS:
            session.end(session_id, "host", "Ended because nobody was listening")
        time.sleep(SECONDS_BETWEEN_UPDATES)


def main(session_id, service):
    server_address = settings.read()["server"]
    room = rooms.hosted_room(server_address) if server_address else None
    try:
        connection = open_host(room)
    except ConnectionFailed as error:
        session.end(session_id, "host", str(error))
        return
    share(session_id, PLAYERS[service](), connection)
    connection.close(is_invite_replaced=room is not None and rooms.is_replaced(room))


if __name__ == "__main__":
    main(*sys.argv[1:])
