from sqlalchemy.orm import Session
from app.services.user_service import UserService
from app.core.security import verify_password
from app.core.exceptions import CredentialsException

class AuthService:
    def __init__(self, session: Session):
        self.user_service = UserService(session)

    def authenticate_user(self, email: str, password: str):
        user = self.user_service.get_user_by_email(email)
        if not user:
            raise CredentialsException()
        if not verify_password(password, user.hashed_password):
            raise CredentialsException()
        return user
