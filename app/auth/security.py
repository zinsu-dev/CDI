import hashlib

import bcrypt


def _bcrypt_compatible(password: str) -> bytes:
    encoded = password.encode("utf-8")
    if len(encoded) > 72:
        encoded = hashlib.sha256(encoded).hexdigest().encode("utf-8")
    return encoded


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(_bcrypt_compatible(password), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(
        _bcrypt_compatible(plain_password),
        hashed_password.encode("utf-8"),
    )
