// Controls the Spotify app for spotify.py. Never starts it, except to load a song.
ObjC.import("Foundation")

const appIdentifier = "com.spotify.client"
const secondsBetweenChecks = 0.1
const startChecks = 100
const secondsToLoad = 5
const notAllowed = -1743

const spotify = () => Application(appIdentifier)

const commands = { read, load, play, pause, seek, next }

function run([command, option]) {
  try {
    return JSON.stringify({ track: commands[command](option) ?? null })
  } catch (error) {
    const problem = error.errorNumber === notAllowed
      ? "Allow Spotify under Python, osascript or Sift in System Settings → Privacy & Security → Automation"
      : `Spotify: ${error.message}`
    return JSON.stringify({ problem })
  }
}

function read() {
  const app = spotify()
  if (!app.running()) return null
  const state = app.playerState()
  if (state === "stopped") return null

  const track = app.currentTrack
  const uri = track.id()
  if (isAd(uri)) return null

  return {
    uri,
    title: track.name(),
    artist: track.artist(),
    album: track.album(),
    duration: track.duration() / 1000,
    position: app.playerPosition(),
    playing: state === "playing",
  }
}

const isAd = (uri) => uri.startsWith("spotify:ad:")

const isAdPlaying = () => spotify().playerState() !== "stopped" && isAd(spotify().currentTrack.id())

// Returns null if Spotify can't play the song, for example in this country.
function load(uri) {
  if (!spotify().running()) startInBackground()
  const before = read()

  spotify().playTrack(uri)

  const deadline = Date.now() + secondsToLoad * 1000
  while (Date.now() < deadline) {
    const now = read()
    // Spotify may play the same song under another id.
    if (now?.playing && (now.uri === uri || now.uri !== before?.uri)) return now
    delay(secondsBetweenChecks)
  }
  if (isAdPlaying()) throw new Error("the song starts after the ad")
  return null
}

function startInBackground() {
  $.NSTask.launchedTaskWithLaunchPathArguments("/usr/bin/open", ["-g", "-b", appIdentifier])
  for (let check = 0; check < startChecks; check++) {
    delay(secondsBetweenChecks)
    if (isReady()) return
  }
  throw new Error("the app didn’t start")
}

function isReady() {
  try {
    return spotify().running() && Boolean(spotify().playerState())
  } catch (error) {
    if (error.errorNumber === notAllowed) throw error
    return false
  }
}

function play() {
  if (spotify().running()) spotify().play()
}

function pause() {
  if (spotify().running()) spotify().pause()
}

function next() {
  if (spotify().running()) spotify().nextTrack()
}

function seek(position) {
  if (spotify().running()) spotify().playerPosition = Number(position)
}
