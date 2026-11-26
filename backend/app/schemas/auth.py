from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str

    model_config = {"from_attributes": True}


class ProfileUpdate(BaseModel):
    """Самостоятельная правка своего аккаунта. Смена почты/пароля — только
    с текущим паролем (защита от чужого человека за открытым ноутбуком)."""
    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: str | None = Field(default=None, min_length=3, max_length=200)
    current_password: str | None = None
    new_password: str | None = Field(default=None, min_length=6, max_length=200)
