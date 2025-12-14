from __future__ import annotations
from typing import TYPE_CHECKING
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm, OAuth2PasswordBearer
from pwdlib import PasswordHash
from jwt.exceptions import InvalidTokenError
import jwt

from setup import jsonLoad

if TYPE_CHECKING:
    from schemas import User, UserSql

SECRETKEY: str = jsonLoad(Path("configs/secrets.json"))["secretKey"]  # type:ignore
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

ACCESS_TOKEN_COOKIE_NAME = "access_token"


oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/users/login",
    auto_error=False,
)
password_hash = PasswordHash.recommended()


def AuthUser(email: str, password: str) -> bool:
    from schemas import UserSql

    user = UserSql.getOne(email)
    if user is None:
        return False
    # return True only when the hashed password matches
    return verifyPassword(password, user.hashedPassword)


def getCurrentUser(
    request: Request, token: str | None = Depends(oauth2_scheme)
) -> "User | None":
    if token is None:
        token = request.cookies.get(ACCESS_TOKEN_COOKIE_NAME)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    user = decodeToken(token)
    if user is None:
        # 401 Unauthorized when token is invalid
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    return user.asUser()


def verifyPassword(rawPassword: str, hashedPassword: str) -> bool:
    return password_hash.verify(rawPassword, hashedPassword)


def hashPassword(rawPassword: str) -> str:
    return password_hash.hash(rawPassword)


def generateToken(email: str) -> str:
    """Generate a JWT token with subject=email and expiration."""
    to_encode = {"sub": email, "iat": int(datetime.now(tz=timezone.utc).timestamp())}
    expire = datetime.now(tz=timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRETKEY, algorithm=ALGORITHM)


def decodeToken(token: str) -> "UserSql | None":
    from schemas import UserSql

    try:
        payload = jwt.decode(token, SECRETKEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
    except jwt.ExpiredSignatureError:
        return None
    except (InvalidTokenError, jwt.DecodeError):
        return None
    user = UserSql.getOne(email)
    return user


if __name__ == "__main__":
    if input("making dummy user account! okay? y/N") == "y":
        from schemas import UserSql

        print("required informations: name, email, password")
        username = input("input username (example: johndoe )")
        email = input("input email (example: test@example.com )")
        password = input("input pasword (example: test )")
        dummydata = UserSql(
            user_id=0, name=username, email=email, password=hashPassword(password)
        )
        dummydata.create()
        print("done!")
