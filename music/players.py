"""Chooses the music app for a session."""
import json
from pathlib import Path

from music.player import PlayerError, run
from music.spotify import Spotify
from music.youtube_music import YouTubeMusic

PLAYERS = {player.service: player for player in (YouTubeMusic, Spotify)}


def possible_players():
    """Returns more than one only if the user has to choose."""
    players = [player() for player in PLAYERS.values()]
    apps = json.loads(run([
        "/usr/bin/osascript", "-l", "JavaScript", str(Path(__file__).with_name("apps.js")),
        *(player.app_identifier for player in players),
    ]))
    installed = [player for player in players if apps[player.app_identifier]["isInstalled"]]
    if not installed:
        raise PlayerError("Install Spotify, or YouTube Music as an app in Chrome")
    ready = [player for player in installed if not player.missing_requirement()]
    if not ready:
        raise PlayerError(installed[0].missing_requirement())
    running = [player for player in ready if apps[player.app_identifier]["isRunning"]] or ready
    if len(running) == 1:
        return running
    return [player for player in running if _is_playing(player)] or running


def _is_playing(player):
    try:
        song = player.read_song()
    except PlayerError:
        return False
    return song is not None and song.playing
