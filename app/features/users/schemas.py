from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
Login = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        pattern=r"^[a-zA-Z0-9_.-]{3,40}$",
    ),
]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    login: Login
    password: Password


class BrowserCredentials(Credentials):
    remember_me: bool = False


class BrowserAccess(BaseModel):
    access_token: str


class Registration(Credentials):
    first_name: Name
    last_name: Name


class PasswordChange(Input):
    current_password: Password
    new_password: Password


class Refresh(Input):
    refresh_token: Annotated[
        str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")
    ]


class Tokens(Refresh):
    access_token: str
    token_type: str = "bearer"


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    first_name: str
    last_name: str
    login: str
