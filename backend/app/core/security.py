"""Password hashing and separately typed, signed JWTs."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
import jwt
from app.core.config import settings

ITERATIONS = 600_000

def get_password_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), ITERATIONS)
    return f'pbkdf2_sha256${ITERATIONS}${salt}${digest.hex()}'

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        scheme, rounds, salt, digest = hashed_password.split('$')
        if scheme != 'pbkdf2_sha256' or int(rounds) != ITERATIONS:
            return False
        calculated = hashlib.pbkdf2_hmac('sha256', plain_password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(calculated.hex(), digest)
    except (ValueError, TypeError):
        return False

def _create(data, duration, token_type):
    return jwt.encode({**data, 'exp': datetime.now(timezone.utc) + duration,
                       'type': token_type, 'jti': secrets.token_hex(16)},
                      settings.SECRET_KEY, algorithm=settings.ALGORITHM)

def create_access_token(data, expires_delta=None):
    return _create(data, expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES), 'access')

def create_refresh_token(data, expires_delta=None):
    return _create(data, expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS), 'refresh')

def decode_token(token, expected_type):
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM], options={'require': ['exp', 'sub', 'type']})
    if payload['type'] != expected_type:
        raise jwt.InvalidTokenError('Wrong token type')
    return payload
