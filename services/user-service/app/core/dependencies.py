from typing import Generator
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from jose import jwt
from pydantic import ValidationError

from app.db.session import SessionLocal
from app.core.config import get_settings
from app.core.security import ALGORITHM
from app.core.exceptions import CredentialsException, NotFoundException
from app.models.user import User
from app.schemas.auth import TokenPayload
from app.repositories.user_repository import UserRepository

settings = get_settings()
reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/auth/login"
)

def get_db() -> Generator:
    try:
        db = SessionLocal()
        yield db
    finally:
        db.close()

def get_current_user(
    db: Session = Depends(get_db), token: str = Depends(reusable_oauth2)
) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except (jwt.JWTError, ValidationError):
        raise CredentialsException()
    
    user = UserRepository(db).get(user_id=int(token_data.sub))
    if not user:
        raise NotFoundException(detail="User not found")
    return user

def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    if not current_user.is_active:
        raise CredentialsException()
    return current_user
