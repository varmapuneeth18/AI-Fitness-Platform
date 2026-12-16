from datetime import datetime, timedelta, timezone
from typing import Optional
import os

import bcrypt
from jose import jwt

from database import DATABASE_URL

# A real secret is required anywhere except local SQLite dev. Falling back to a
# known default in production would let anyone forge login tokens.
_DEV_SECRET = "dev-only-insecure-secret"
SECRET_KEY = os.getenv("SECRET_KEY") or ""
if not SECRET_KEY:
    if DATABASE_URL.startswith("sqlite"):
        SECRET_KEY = _DEV_SECRET
    else:
        raise RuntimeError("SECRET_KEY must be set when not running on local SQLite")

ALGORITHM = "HS256"
# Long enough that a gym session or a day of food logging isn't interrupted.
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", str(60 * 24 * 7)))

# bcrypt only reads the first 72 bytes; newer bcrypt versions raise instead of
# truncating, so truncate explicitly (same behaviour as before for hashes already stored).
def _pw_bytes(password: str) -> bytes:
    return password.encode("utf-8")[:72]


def verify_password(plain_password: str, hashed_password: Optional[str]) -> bool:
    if not hashed_password:
        return False
    try:
        return bcrypt.checkpw(_pw_bytes(plain_password), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(_pw_bytes(password), bcrypt.gensalt()).decode("utf-8")


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
