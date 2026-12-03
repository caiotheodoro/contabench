"""An operator's attestation of the H4 signoff record: an OpenSSH signature, read offline.

DECISIONS.md D103. No model call, no `test_frozen` item, no network, no subprocess.

`scripts/h4_signoff.py` could tell that a signature was consistent with the evidence and could
not tell who wrote it (D099, known limit 2). Commit authorship does not tell either: the rules
of this repository have every author, agent or not, commit under the operator's name. What an
agent with write access to the repository does not have is the private half of the operator's
signing key. This module reads the signature `ssh-keygen -Y sign` writes with that key:

    ssh-keygen -Y sign -f <private key> -n contabench-h4-signoff <payload file>

and verifies it against one enrolled public key with nothing but the standard library. Only
`ssh-ed25519` keys are read: Ed25519 verification is short enough to carry here (RFC 8032,
section 5.1), and a key of another type is refused, not half-verified.

The signing half exists for the rehearsal and for tests. `rehearsal_key()` is a key whose
private half is derived from a sentence printed in this file; anybody can sign with it, and
`scripts/h4_signoff.py` refuses it by name so that a rehearsed record is never a signature.
"""

from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass

NAMESPACE = "contabench-h4-signoff"
KEY_TYPE = "ssh-ed25519"
_MAGIC = b"SSHSIG"
_ARMOR_BEGIN = "-----BEGIN SSH SIGNATURE-----"
_ARMOR_END = "-----END SSH SIGNATURE-----"
_HASHES = {"sha256": hashlib.sha256, "sha512": hashlib.sha512}
REHEARSAL_SEED_TEXT = (
    "contabench H4 signoff rehearsal key. The private half is this sentence, hashed. "
    "It is public by construction and signs nothing."
)


class AttestationError(ValueError):
    """The signature, the key or the armour is not one this module reads."""


# ---------------------------------------------------------------------------
# Ed25519 (RFC 8032). Variable time: the verifier holds no secret, and the only private keys
# ever given to `sign` are the rehearsal's and a test's, which are public.
# ---------------------------------------------------------------------------

_P = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_I = pow(2, (_P - 1) // 4, _P)
_Point = tuple[int, int, int, int]


def _recover_x(y: int, sign: int) -> int | None:
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _I % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


_GY = 4 * pow(5, _P - 2, _P) % _P
_GX = _recover_x(_GY, 0)
assert _GX is not None
_G: _Point = (_GX, _GY, 1, _GX * _GY % _P)
_ZERO: _Point = (0, 1, 1, 0)


def _add(p: _Point, q: _Point) -> _Point:
    a = (p[1] - p[0]) * (q[1] - q[0]) % _P
    b = (p[1] + p[0]) * (q[1] + q[0]) % _P
    c = 2 * p[3] * q[3] * _D % _P
    d = 2 * p[2] * q[2] % _P
    e, f, g, h = b - a, d - c, d + c, b + a
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _mul(s: int, p: _Point) -> _Point:
    q = _ZERO
    while s > 0:
        if s & 1:
            q = _add(q, p)
        p = _add(p, p)
        s >>= 1
    return q


def _equal(p: _Point, q: _Point) -> bool:
    return (p[0] * q[2] - q[0] * p[2]) % _P == 0 and (p[1] * q[2] - q[1] * p[2]) % _P == 0


def _compress(p: _Point) -> bytes:
    zinv = pow(p[2], _P - 2, _P)
    x, y = p[0] * zinv % _P, p[1] * zinv % _P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decompress(s: bytes) -> _Point | None:
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, x * y % _P)


def _h512(data: bytes) -> int:
    return int.from_bytes(hashlib.sha512(data).digest(), "little")


def _expand(seed: bytes) -> tuple[int, bytes]:
    if len(seed) != 32:
        raise AttestationError("an Ed25519 seed is 32 bytes")
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def ed25519_public(seed: bytes) -> bytes:
    a, _ = _expand(seed)
    return _compress(_mul(a, _G))


def ed25519_sign(seed: bytes, message: bytes) -> bytes:
    a, prefix = _expand(seed)
    public = _compress(_mul(a, _G))
    r = _h512(prefix + message) % _L
    big_r = _compress(_mul(r, _G))
    h = _h512(big_r + public + message) % _L
    return big_r + ((r + h * a) % _L).to_bytes(32, "little")


def ed25519_verify(public: bytes, message: bytes, signature: bytes) -> bool:
    """RFC 8032 verification. A signature with `S` not below the group order is refused."""
    if len(public) != 32 or len(signature) != 64:
        return False
    a = _decompress(public)
    big_r = _decompress(signature[:32])
    s = int.from_bytes(signature[32:], "little")
    if a is None or big_r is None or s >= _L:
        return False
    h = _h512(signature[:32] + public + message) % _L
    return _equal(_mul(s, _G), _add(big_r, _mul(h, a)))


# ---------------------------------------------------------------------------
# OpenSSH public keys and the SSHSIG container (PROTOCOL.sshsig)
# ---------------------------------------------------------------------------


def _string(data: bytes) -> bytes:
    return len(data).to_bytes(4, "big") + data


def _take(blob: bytes, pos: int) -> tuple[bytes, int]:
    if pos + 4 > len(blob):
        raise AttestationError("truncated")
    n = int.from_bytes(blob[pos : pos + 4], "big")
    if pos + 4 + n > len(blob):
        raise AttestationError("truncated")
    return blob[pos + 4 : pos + 4 + n], pos + 4 + n


def _b64(text: str) -> bytes:
    try:
        return base64.b64decode(text, validate=True)
    except ValueError as exc:
        raise AttestationError(f"not base64: {exc}") from None


@dataclass(frozen=True)
class PublicKey:
    """One `ssh-ed25519` public key: the 32 bytes and the wire blob that names its type."""

    raw: bytes

    @property
    def blob(self) -> bytes:
        return _string(KEY_TYPE.encode()) + _string(self.raw)

    @property
    def line(self) -> str:
        """`ssh-ed25519 <base64>`, with no comment."""
        return f"{KEY_TYPE} {base64.b64encode(self.blob).decode()}"

    @property
    def fingerprint(self) -> str:
        """As `ssh-keygen -l` prints it: `SHA256:` and the unpadded base64 of the blob's hash."""
        digest = base64.b64encode(hashlib.sha256(self.blob).digest()).decode().rstrip("=")
        return f"SHA256:{digest}"


def _key_from_blob(blob: bytes) -> PublicKey:
    kind, pos = _take(blob, 0)
    if kind != KEY_TYPE.encode():
        raise AttestationError(
            f"the key is of type {kind.decode('ascii', 'replace')!r}; only {KEY_TYPE} is read"
        )
    raw, pos = _take(blob, pos)
    if pos != len(blob) or len(raw) != 32 or _decompress(raw) is None:
        raise AttestationError(f"not a well-formed {KEY_TYPE} key")
    return PublicKey(raw)


_KEY_LINE = re.compile(r"(?P<type>[a-z0-9@.\-]+) (?P<b64>[A-Za-z0-9+/]+={0,2})")


def parse_public_key(line: str) -> PublicKey:
    """A key written as `ssh-ed25519 <base64>` and nothing else: no comment, no options."""
    match = _KEY_LINE.fullmatch(line) if isinstance(line, str) else None
    if match is None:
        raise AttestationError("a public key is written `ssh-ed25519 <base64>` with no comment")
    if match["type"] != KEY_TYPE:
        raise AttestationError(f"the key is of type {match['type']!r}; only {KEY_TYPE} is read")
    return _key_from_blob(_b64(match["b64"]))


def signed_data(message: bytes, hash_name: str = "sha512", namespace: str = NAMESPACE) -> bytes:
    """What the key signs: the magic, the namespace, the hash's name and the message's hash."""
    digest = _HASHES[hash_name](message).digest()
    return (
        _MAGIC
        + _string(namespace.encode())
        + _string(b"")
        + _string(hash_name.encode())
        + _string(digest)
    )


def armor(blob: bytes) -> list[str]:
    body = base64.b64encode(blob).decode()
    return [_ARMOR_BEGIN, *(body[i : i + 70] for i in range(0, len(body), 70)), _ARMOR_END]


def dearmor(lines: object) -> bytes:
    """The blob of an armoured signature given as the list of its lines."""
    if (
        not isinstance(lines, list)
        or len(lines) < 3
        or not all(isinstance(line, str) for line in lines)
        or lines[0] != _ARMOR_BEGIN
        or lines[-1] != _ARMOR_END
    ):
        raise AttestationError(
            "the signature is the list of the lines ssh-keygen -Y sign wrote, armour included"
        )
    body = "".join(lines[1:-1])
    if not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", body):
        raise AttestationError("the armoured body is not base64")
    return _b64(body)


def sign(seed: bytes, message: bytes, namespace: str = NAMESPACE) -> list[str]:
    """The armoured SSHSIG `ssh-keygen -Y sign` would write. For the rehearsal and tests."""
    key = PublicKey(ed25519_public(seed))
    signature = ed25519_sign(seed, signed_data(message, "sha512", namespace))
    blob = (
        _MAGIC
        + (1).to_bytes(4, "big")
        + _string(key.blob)
        + _string(namespace.encode())
        + _string(b"")
        + _string(b"sha512")
        + _string(_string(KEY_TYPE.encode()) + _string(signature))
    )
    return armor(blob)


def verify(lines: object, message: bytes, key: PublicKey, namespace: str = NAMESPACE) -> None:
    """Raise `AttestationError` unless `lines` is `key`'s signature of `message` in `namespace`.

    The key inside the signature is compared with `key` and never trusted for itself: a
    signature that verifies under the key it carries says only that somebody signed.
    """
    blob = dearmor(lines)
    if blob[:6] != _MAGIC or len(blob) < 10 or int.from_bytes(blob[6:10], "big") != 1:
        raise AttestationError("not a version 1 SSHSIG signature")
    pos = 10
    key_blob, pos = _take(blob, pos)
    ns, pos = _take(blob, pos)
    reserved, pos = _take(blob, pos)
    hash_name, pos = _take(blob, pos)
    sig_blob, pos = _take(blob, pos)
    if pos != len(blob):
        raise AttestationError("bytes after the signature")
    inner = _key_from_blob(key_blob)
    if inner.raw != key.raw:
        raise AttestationError(
            f"signed by {inner.fingerprint}, which is not the enrolled key {key.fingerprint}"
        )
    if ns != namespace.encode():
        raise AttestationError(
            f"signed in the namespace {ns.decode('utf-8', 'replace')!r}, not {namespace!r}"
        )
    if reserved != b"":
        raise AttestationError("the reserved field is not empty")
    name = hash_name.decode("ascii", "replace")
    if name not in _HASHES:
        raise AttestationError(f"hash {name!r} is not one of {sorted(_HASHES)}")
    sig_type, at = _take(sig_blob, 0)
    signature, at = _take(sig_blob, at)
    if sig_type != KEY_TYPE.encode() or at != len(sig_blob) or len(signature) != 64:
        raise AttestationError(f"not a {KEY_TYPE} signature")
    if not ed25519_verify(key.raw, signed_data(message, name, namespace), signature):
        raise AttestationError("the signature does not verify: the payload or the key is another")


def rehearsal_seed() -> bytes:
    return hashlib.sha256(REHEARSAL_SEED_TEXT.encode("utf-8")).digest()


def rehearsal_key() -> PublicKey:
    """The key every rehearsed record is signed with. Its private half is public."""
    return PublicKey(ed25519_public(rehearsal_seed()))
