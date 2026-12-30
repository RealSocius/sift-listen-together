"""How a host reaches its guests: directly in the same Wi-Fi, or through an ntfy server."""
from connections.direct import DirectGuest, DirectHost
from connections.invites import DirectInvite, decode_invite
from connections.server import ServerGuest, ServerHost


def open_host(server_address):
    """Raises ConnectionFailed."""
    return ServerHost(server_address) if server_address else DirectHost()


def open_guest(invite_code):
    """Raises InvalidInvite."""
    invite = decode_invite(invite_code)
    return DirectGuest(invite) if isinstance(invite, DirectInvite) else ServerGuest(invite)
