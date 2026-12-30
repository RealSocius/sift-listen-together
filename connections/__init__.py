"""How a host reaches its guests: directly in the same Wi-Fi, or through an ntfy server."""
from connections.direct import DirectGuest, DirectHost
from connections.invites import DirectInvite, decode_invite
from connections.server_guest import ServerGuest
from connections.server_host import ServerHost


def open_host(room):
    """Connects directly without a room on a server. Raises ConnectionFailed."""
    return ServerHost(room) if room else DirectHost()


def open_guest(invite_code, wait_seconds, identity):
    """Raises InvalidInvite."""
    invite = decode_invite(invite_code)
    return DirectGuest(invite) if isinstance(invite, DirectInvite) else ServerGuest(invite, wait_seconds, identity)
