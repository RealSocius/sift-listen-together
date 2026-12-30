# Listen Together for Sift

Hear the same song at the same time in YouTube Music, each on your own Mac, from [Sift](https://github.com/vincenzoauricchio/sift). One person picks the music, and the others follow the song, the position, and pauses.

## Install

Everybody needs a Mac with Apple silicon, Sift 0.8.0 or later, YouTube Music [installed as an app](https://support.google.com/chrome/answer/9658361) in Google Chrome, and Python from Apple's command line tools (`xcode-select --install`).

1. Run `brew install media-control`.
2. In the plugin settings of Sift, turn on **Allow plugins** and add both:
   - `https://github.com/RealSocius/sift-youtube-music`
   - `https://github.com/RealSocius/sift-listen-together`

## Use

Search for **Listen Together** in Sift.

- **Start a Session** copies an invite. Send it to up to 10 people on the same Wi-Fi.
- **Join a Session** takes an invite. The host's songs replace your queue.
- **End Session** or **Leave Session** stops it. A session without guests ends by itself after 30 minutes.

macOS may ask whether Google Chrome may be controlled, and whether Python may accept incoming connections.

## Good to know

- The players can be up to about a second apart. Use headphones if you are in the same room.
- Some networks and security software block connections between computers. Try letting somebody else host, or ask whoever runs the network.
- Songs are found with the search of the YouTube Music website. If one isn't found, guests don't hear it.
- Ads interrupt only the player that shows them.

## Privacy and security

- Guests connect directly to the host's Mac on port 47800, only during a session. There is no server and no account in between.
- The connection is encrypted with TLS. The invite has the fingerprint of the host's certificate, so nobody can pose as the host, and a key, so nobody can join without the invite.
- An invite also has the host's address in the local network. Only share it with people who should listen. Each session has a new one.
- Guests receive the title, artist, length, and position of the current song, and nothing else. The music itself comes from YouTube Music on each Mac.

This project has nothing to do with YouTube or Google.

## License

[MIT](LICENSE)
