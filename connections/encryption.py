"""AEAD_AES_256_CBC_HMAC_SHA_512 from RFC 7518, section 5.2, with the AES of macOS."""
import base64
import ctypes
import hmac
import secrets

KEY_BYTES = 64
HALF_KEY_BYTES = 32
BLOCK_BYTES = 16
TAG_BYTES = 32

# From CommonCryptor.h.
ENCRYPT, DECRYPT = 0, 1
AES = 0
PKCS7_PADDING = 1

_system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
_system.CCCrypt.restype = ctypes.c_int32
_system.CCCrypt.argtypes = [
    ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
    ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p,
    ctypes.c_char_p, ctypes.c_size_t,
    ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t),
]


class NotAuthentic(ValueError):
    pass


def seal(key, plaintext, context):
    """The context isn't in the result, but has to be the same to open it."""
    initialization_vector = secrets.token_bytes(BLOCK_BYTES)
    ciphertext = _aes(ENCRYPT, key, initialization_vector, plaintext)
    tag = _tag(key, initialization_vector, ciphertext, context)
    return base64.urlsafe_b64encode(initialization_vector + ciphertext + tag).decode()


def unseal(key, sealed, context):
    try:
        content = base64.b64decode(sealed, altchars=b"-_", validate=True)
    except (ValueError, TypeError) as error:
        raise NotAuthentic from error
    initialization_vector, ciphertext, tag = content[:BLOCK_BYTES], content[BLOCK_BYTES:-TAG_BYTES], content[-TAG_BYTES:]
    if not hmac.compare_digest(tag, _tag(key, initialization_vector, ciphertext, context)):
        raise NotAuthentic
    return _aes(DECRYPT, key, initialization_vector, ciphertext)


def _tag(key, initialization_vector, ciphertext, context):
    context_bits = (len(context) * 8).to_bytes(8, "big")
    content = context + initialization_vector + ciphertext + context_bits
    return hmac.new(key[:HALF_KEY_BYTES], content, "sha512").digest()[:TAG_BYTES]


def _aes(operation, key, initialization_vector, content):
    if len(key) != KEY_BYTES or len(initialization_vector) != BLOCK_BYTES:
        raise ValueError("Wrong key or initialization vector")
    result = ctypes.create_string_buffer(len(content) + BLOCK_BYTES)
    result_length = ctypes.c_size_t()
    status = _system.CCCrypt(
        operation, AES, PKCS7_PADDING,
        key[HALF_KEY_BYTES:], HALF_KEY_BYTES, initialization_vector,
        content, len(content),
        result, len(result), ctypes.byref(result_length),
    )
    if status != 0:
        raise ValueError(f"CCCrypt failed with {status}")
    return result.raw[:result_length.value]
