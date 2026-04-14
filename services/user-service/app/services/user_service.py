from sqlalchemy.orm import Session
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreate, UserUpdate
from app.core.exceptions import BadRequestException, NotFoundException

class UserService:
    def __init__(self, session: Session):
        self.repository = UserRepository(session)

    def get_user(self, user_id: int):
        user = self.repository.get(user_id)
        if not user:
            raise NotFoundException(detail="User not found")
        return user

    def get_user_by_email(self, email: str):
        return self.repository.get_by_email(email)

    def create_user(self, user_in: UserCreate):
        user = self.repository.get_by_email(user_in.email)
        if user:
            raise BadRequestException(detail="The user with this user name already exists in the system.")
        return self.repository.create(user_in)

    def update_user(self, user_id: int, user_in: UserUpdate):
        user = self.repository.get(user_id)
        if not user:
            raise NotFoundException(detail="User not found")
        return self.repository.update(user, user_in)
