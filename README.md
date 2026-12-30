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

- **Start a Session** copies an invite. Send it to the people who should listen. Through a server, it also works for your next sessions.
- **Join a Session** takes an invite and your name. The host's songs replace your queue. **Rejoin the Last Session** comes back without the invite, and **Wait for the Next Session** waits up to 12 hours.
- **New Invite** makes the old invite useless, for example after it got into the wrong hands.
- **End Session** or **Leave Session** stops it. A session ends by itself after 30 minutes without guests. If the host disappears, guests wait 15 minutes.
- **Skip Songs No Guest Has** goes to the next song if none of the guests has the current one in their music app. It stops after 5 songs in a row. The host can turn it off.
- **Check Connection** tests the way to the server and gives you a result to send, without your invite.

macOS may ask whether Google Chrome or Spotify may be controlled, and whether Python may accept incoming connections.

## Two ways to connect

**In the same Wi-Fi**, up to 10 guests connect directly to the host's Mac. This needs no setup, but some networks and security software block connections between computers.

**Through a server**, it works anywhere, because every Mac only connects outward. The host chooses **Server** under **Listen Together** and enters the address of an [ntfy](https://ntfy.sh) server, such as `https://ntfy.example.com`. Guests don't have to set anything, because the address is in the invite.

Any ntfy server with https works if everyone may read and write topics that start with `listen-`. With your own server, these settings are enough:

```yaml
auth-file: /var/lib/ntfy/user.db
auth-default-access: deny-all
auth-access:
  - "*:listen-*:rw"
cache-duration: 10m
```

## Good to know

- The players can be up to about a second apart. Use headphones if you are in the same room.
- If a guest can't join in the same Wi-Fi, let somebody else host or use a server.
- Through a server, the clocks of the Macs have to be right. Sift says so if they differ.
- Versions of this plugin work together unless Sift says that somebody has to update.
- If a song isn't found in a guest's music app, the guest sees a message and joins in again with the next song.
- On Spotify, a guest may briefly hear another version of a song while the right one is found.
- Ads interrupt only the player that shows them.

## Privacy and security

- **In the same Wi-Fi**, there is no server in between. Guests connect to the host's Mac on port 47800, only during a session. The connection is encrypted with TLS, and the invite has the fingerprint of the host's certificate, so nobody can pose as the host.
- **Through a server**, messages are encrypted on the sender's Mac and only opened by people with the invite (AES-256 with HMAC-SHA-512, [RFC 7518](https://www.rfc-editor.org/rfc/rfc7518#section-5.2)). The server sees the internet addresses of the Macs, when messages are sent and how large they are, and the random name of the room. It doesn't see songs or names.
- The host signs every message (ECDSA with P-256), so nobody else can control the guests' music, not even somebody with the invite. The key for it stays on the host's Mac.
- Guests tell the host the name they entered, their music app, whether they found the song, and how far apart they are. Every Mac signs with a key of its own, but a name is only what somebody typed.
- Anybody with the invite can listen, until you make a new one. If songs that no guest has are skipped, they can also cause that. The invite has the address of the server, or of the host in the Wi-Fi.
- Keys and invites are in files that only your user account can read.
- Guests receive the title, artist, album, length, and position of the current song, whether it is playing, and its Spotify address if the host uses Spotify. The music itself comes from the music app on each Mac.
- Guests on YouTube Music search its website for the title and artist.
- Guests on Spotify send the title, artist, and album to [ListenBrainz](https://listenbrainz.org), a public music database, if the host uses YouTube Music. Nothing else is sent, and no account is involved.

This project has nothing to do with YouTube, Google, Spotify, or ListenBrainz.

## License

[MIT](LICENSE)
