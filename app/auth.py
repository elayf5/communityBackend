"""Authentication and authorization.

The frontend signs in with Google through Amazon Cognito and sends the Cognito
**ID token** as `Authorization: Bearer <token>`. This module verifies it against the
user pool's public keys, creates the user row on first request, and decides the role.

Admin = member of the Cognito group "admin" OR a verified email listed in ADMIN_EMAILS.
Everyone else is a customer. (This replaces the Row Level Security that Supabase gave
you: here every endpoint checks permissions in code.)
"""

from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .models import Role, User

settings = get_settings()
bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized(detail: str = "Invalid or missing credentials") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


@lru_cache
def _jwk_client() -> PyJWKClient:
    return PyJWKClient(settings.cognito_jwks_url, cache_keys=True)


def _claims_from_cognito(token: str) -> dict:
    try:
        signing_key = _jwk_client().get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=["RS256"],
            issuer=settings.cognito_issuer,
            audience=settings.cognito_app_client_id,
            options={"require": ["exp", "iat", "iss", "sub", "aud"]},
        )
    except jwt.PyJWTError:
        raise _unauthorized()
    if claims.get("token_use") != "id":
        raise _unauthorized("Send the Cognito ID token, not the access token")
    return claims


def _claims_from_dev_token(token: str) -> dict:
    """Local development only: `Bearer dev-admin`, `Bearer dev-dana`, ..."""
    if not token.startswith("dev-") or len(token) <= 4:
        raise _unauthorized("In dev mode use a token like 'dev-admin' or 'dev-customer'")
    name = token[4:]
    return {
        "sub": token,
        "email": f"{name}@communitea.local",
        "email_verified": True,
        "name": name.title(),
        "cognito:groups": ["admin"] if name == "admin" else [],
    }


def _is_admin(claims: dict) -> bool:
    if "admin" in (claims.get("cognito:groups") or []):
        return True
    email = (claims.get("email") or "").lower()
    verified = claims.get("email_verified") in (True, "true")
    return bool(email and verified and email in settings.admin_email_set)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise _unauthorized()

    if settings.auth_mode == "dev":
        claims = _claims_from_dev_token(creds.credentials)
    else:
        claims = _claims_from_cognito(creds.credentials)

    sub = claims["sub"]
    email = claims.get("email") or ""
    role = Role.admin if _is_admin(claims) else Role.customer

    user = db.scalar(select(User).where(User.cognito_sub == sub))
    if user is None:
        user = User(
            cognito_sub=sub,
            email=email,
            full_name=claims.get("name") or (email.split("@")[0] if email else ""),
            avatar_url=claims.get("picture"),
            role=role,
        )
        db.add(user)
        try:
            db.commit()
        except IntegrityError:  # two first requests raced; the other one won
            db.rollback()
            user = db.scalar(select(User).where(User.cognito_sub == sub))
            if user is None:
                raise _unauthorized()
        return user

    changed = False
    if user.role != role:
        user.role = role
        changed = True
    if email and user.email != email:
        user.email = email
        changed = True
    if changed:
        db.commit()
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return user
