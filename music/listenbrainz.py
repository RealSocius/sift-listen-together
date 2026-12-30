"""Finds songs on Spotify with ListenBrainz, a public music database that needs no login."""
import json
import re

from music.player import PlayerError, run
from music.song import SPOTIFY_ID

SEARCH_URL = "https://labs.api.listenbrainz.org/spotify-id-from-metadata/json"
TIMEOUT_SECONDS = 20
FEATURED_ARTIST = re.compile(r"[(\[](?:feat\.?|ft\.?|featuring|with)\s+([^)\]]+)", re.IGNORECASE)
ARTIST_SEPARATOR = re.compile(r",\s+|\s+&\s+|\s+(?:feat|ft)\.?\s+", re.IGNORECASE)


def find_spotify_ids(song):
    """Returns the most likely ones first, possibly of other versions."""
    try:
        # Not as an argument, which other programs on this Mac could read.
        answer = run(
            ["/usr/bin/curl", "-q", "-fsS", "--proto", "=https", "--max-time", str(TIMEOUT_SECONDS), "--max-filesize", "1000000",
             "-H", "Content-Type: application/json", "--data-binary", "@-", SEARCH_URL],
            json.dumps(_queries(song)),
        )
    except PlayerError as error:
        raise PlayerError("ListenBrainz, which finds songs for Spotify, doesn’t answer. Trying again") from error
    try:
        found = [spotify_id for match in json.loads(answer) for spotify_id in match["spotify_track_ids"]]
        return [spotify_id for spotify_id in dict.fromkeys(found) if SPOTIFY_ID.fullmatch(spotify_id)]
    except (ValueError, KeyError, TypeError) as error:
        raise PlayerError("ListenBrainz gave an unexpected answer") from error


def _queries(song):
    """The database only knows a song under the exact names of all its artists."""
    featured = FEATURED_ARTIST.search(song.title)
    spellings = [
        (song.artist, song.album, song.title),
        (song.artist, "", song.title),
        (song.artist, "", song.plain_title),
        (f"{song.artist} feat. {featured[1]}" if featured else song.artist, "", song.plain_title),
        (song.artist.replace(", ", " & "), "", song.plain_title),
        (ARTIST_SEPARATOR.split(song.artist)[0], "", song.plain_title),
    ]
    return [
        {"artist_name": artist, "release_name": album, "track_name": title}
        for artist, album, title in dict.fromkeys(spellings)
    ]
