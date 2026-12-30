# Listen Together for Sift

Hear the same song at the same time, each on your own Mac, from [Sift](https://github.com/vincenzoauricchio/sift). One person picks the music, and the others follow the song, the position, and pauses. Everybody uses their own music app: YouTube Music or Spotify, in any combination.

## Install

Everybody needs Sift 0.8.0 or later and Python from Apple's command line tools (`xcode-select --install`). In the plugin settings of Sift, turn on **Allow plugins** and add `https://github.com/RealSocius/sift-listen-together`.

**With Spotify**, you only need the Spotify app. No login or other plugin is necessary.

**With YouTube Music**, you need a Mac with Apple silicon and:

1. YouTube Music [installed as an app](https://support.google.com/chrome/answer/9658361) in Google Chrome.
2. `brew install media-control`
3. The plugin `https://github.com/RealSocius/sift-youtube-music`, added in Sift like this one.

## Use

Search for **Listen Together** in Sift. It uses the music app that is open, or the one that is playing if both are. If that isn't clear, you choose.

- **Start a Session** copies an invite. Send it to up to 10 people on the same Wi-Fi.
- **Join a Session** takes an invite. The host's songs replace your queue.
- **End Session** or **Leave Session** stops it. A session without guests ends by itself after 30 minutes.

macOS may ask whether Google Chrome or Spotify may be controlled, and whether Python may accept incoming connections.

## Good to know

- The players can be up to about a second apart. Use headphones if you are in the same room.
- Some networks and security software block connections between computers. Try letting somebody else host, or ask whoever runs the network.
- Everybody needs the same version of this plugin, or at least one that understands the invite. Sift says so if it doesn't.
- If a song isn't found in a guest's music app, the guest sees a message and joins in again with the next song.
- On Spotify, a guest may briefly hear another version of a song while the right one is found.
- Ads interrupt only the player that shows them.

## Privacy and security

- Guests connect directly to the host's Mac on port 47800, only during a session. There is no server and no account in between.
- The connection is encrypted with TLS. The invite has the fingerprint of the host's certificate, so nobody can pose as the host, and a key, so nobody can join without the invite.
- An invite also has the host's address in the local network. Only share it with people who should listen. Each session has a new one.
- Guests receive the title, artist, album, length, and position of the current song, whether it is playing, and its Spotify address if the host uses Spotify. The music itself comes from the music app on each Mac.
- Guests on YouTube Music search its website for the title and artist.
- Guests on Spotify send the title, artist, and album to [ListenBrainz](https://listenbrainz.org), a public music database, if the host uses YouTube Music. Nothing else is sent, and no account is involved.

This project has nothing to do with YouTube, Google, Spotify, or ListenBrainz.

## License

[MIT](LICENSE)
