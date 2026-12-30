"""ECDSA signatures with P-256 and SHA-256, made by the Security framework of macOS."""
import ctypes
from contextlib import contextmanager

PUBLIC_KEY_BYTES = 65
PRIVATE_KEY_BYTES = 97
KEY_BITS = 256

_foundation = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
_security = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")

_Reference = ctypes.c_void_p
_SIGNATURES = {
    _foundation: {
        "CFRelease": (None, [_Reference]),
        "CFDataCreate": (_Reference, [_Reference, ctypes.c_char_p, ctypes.c_long]),
        "CFDataGetLength": (ctypes.c_long, [_Reference]),
        "CFDataGetBytePtr": (_Reference, [_Reference]),
        "CFNumberCreate": (_Reference, [_Reference, ctypes.c_long, _Reference]),
        "CFDictionaryCreate": (_Reference, [_Reference, _Reference, _Reference, ctypes.c_long, _Reference, _Reference]),
    },
    _security: {
        "SecKeyCreateRandomKey": (_Reference, [_Reference, _Reference]),
        "SecKeyCopyExternalRepresentation": (_Reference, [_Reference, _Reference]),
        "SecKeyCreateWithData": (_Reference, [_Reference, _Reference, _Reference]),
        "SecKeyCreateSignature": (_Reference, [_Reference, _Reference, _Reference, _Reference]),
        "SecKeyVerifySignature": (ctypes.c_ubyte, [_Reference, _Reference, _Reference, _Reference, _Reference]),
    },
}
for _library, _functions in _SIGNATURES.items():
    for _name, (_result, _arguments) in _functions.items():
        _function = getattr(_library, _name)
        _function.restype, _function.argtypes = _result, _arguments

_INTEGER = 9
_ALGORITHM = _Reference.in_dll(_security, "kSecKeyAlgorithmECDSASignatureMessageX962SHA256")


class SigningFailed(Exception):
    pass


def create_private_key():
    """Only returns it, without putting it into the Keychain."""
    with _key_description() as description, _owned(_security.SecKeyCreateRandomKey(description, None)) as key:
        with _owned(_security.SecKeyCopyExternalRepresentation(key, None)) as representation:
            return _bytes(representation)


def public_key_of(private_key):
    # The format of Apple starts with the public key.
    return private_key[:PUBLIC_KEY_BYTES]


def sign(private_key, content):
    with _key(private_key, "kSecAttrKeyClassPrivate") as key, _data(content) as signed:
        with _owned(_security.SecKeyCreateSignature(key, _ALGORITHM, signed, None)) as signature:
            return _bytes(signature)


def is_signed_by(public_key, signature, content):
    with _key(public_key, "kSecAttrKeyClassPublic") as key, _data(content) as signed, _data(signature) as given:
        return _security.SecKeyVerifySignature(key, _ALGORITHM, signed, given, None) == 1


def is_public_key(content):
    try:
        with _key(content, "kSecAttrKeyClassPublic"):
            return len(content) == PUBLIC_KEY_BYTES
    except SigningFailed:
        return False


@contextmanager
def _owned(reference):
    if not reference:
        raise SigningFailed
    try:
        yield reference
    finally:
        _foundation.CFRelease(reference)


@contextmanager
def _key(content, key_class):
    with _key_description(key_class) as description, _data(content) as data:
        with _owned(_security.SecKeyCreateWithData(data, description, None)) as key:
            yield key


def _data(content):
    return _owned(_foundation.CFDataCreate(None, content, len(content)))


@contextmanager
def _key_description(key_class=None):
    bits = ctypes.c_int(KEY_BITS)
    with _owned(_foundation.CFNumberCreate(None, _INTEGER, ctypes.byref(bits))) as size:
        entries = {_constant("kSecAttrKeyType"): _constant("kSecAttrKeyTypeECSECPrimeRandom"), _constant("kSecAttrKeySizeInBits"): size}
        if key_class:
            entries[_constant("kSecAttrKeyClass")] = _constant(key_class)
        names, values = (_Reference * len(entries))(*entries), (_Reference * len(entries))(*entries.values())
        callbacks = [ctypes.addressof(ctypes.c_char.in_dll(_foundation, f"kCFTypeDictionary{kind}CallBacks")) for kind in ("Key", "Value")]
        with _owned(_foundation.CFDictionaryCreate(None, names, values, len(entries), *callbacks)) as description:
            yield description


def _constant(name):
    return _Reference.in_dll(_security, name).value


def _bytes(data):
    return ctypes.string_at(_foundation.CFDataGetBytePtr(data), _foundation.CFDataGetLength(data))
