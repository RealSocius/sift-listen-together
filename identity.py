"""The keys that make this Mac recognizable to a host. They never leave it."""
import base64
import json
from dataclasses import dataclass, field

import session
from connections.keys import create_private_key, public_key_of

FILE = session.FOLDER / "identity"


@dataclass(frozen=True)
class Identity:
    signing_key: bytes = field(repr=False)
    # Separate, because a key should only have one purpose.
    encryption_key: bytes = field(repr=False)

    def public_keys(self):
        return {
            "member": base64.b64encode(public_key_of(self.signing_key)).decode(),
            "encryption_key": base64.b64encode(public_key_of(self.encryption_key)).decode(),
        }


def own_identity():
    """Makes one the first time."""
    try:
        saved = json.loads(FILE.read_text())
        return Identity(base64.b64decode(saved["signing_key"]), base64.b64decode(saved["encryption_key"]))
    except FileNotFoundError:
        identity = Identity(create_private_key(), create_private_key())
        session.write_file(FILE, json.dumps({
            "signing_key": base64.b64encode(identity.signing_key).decode(),
            "encryption_key": base64.b64encode(identity.encryption_key).decode(),
        }))
        return identity
