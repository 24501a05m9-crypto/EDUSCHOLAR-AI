
import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status

from app.core.config import settings
from app.core.rate_limit import enforce_rate_limit, get_client_ip

from app.schemas.user import UserRegister, UserLogin, UserResponse
from app.schemas.token import (
    AccessTokenResponse,
    RefreshTokenRequest,
    TokenResponse,
)

from app.repositories.audit_repository import create_audit_log
from app.repositories.notification_repository import get_or_create_preferences
from app.repositories.user_repository import (
    create_user,
    get_user_by_email,
    get_user_by_id,
    serialize_user,
)
from app.services.notification_service import notify_account_event

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)

from app.core.dependencies import get_current_user


router = APIRouter(tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a student account",
    description="Create a new user account. Public registration always assigns the STUDENT role and never exposes password hashes.",
    responses={409: {"description": "Email is already registered"}},
)
def register_user(
    user_data: UserRegister,
    request: Request,
    background_tasks: BackgroundTasks,
):
    enforce_rate_limit(
        scope="auth_register",
        identifier=get_client_ip(request),
        max_requests=settings.RATE_LIMIT_REGISTER_MAX,
    )

    existing_user = get_user_by_email(user_data.email)

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    hashed_password = hash_password(user_data.password)

    new_user = create_user(
        full_name=user_data.full_name,
        email=user_data.email,
        hashed_password=hashed_password,
        role="STUDENT",
    )

    if new_user is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    user_id = str(new_user["_id"])
    get_or_create_preferences(user_id)

    create_audit_log(
        actor_id=user_id,
        action="USER_REGISTERED",
        entity_type="USER",
        entity_id=user_id,
        metadata={"role": new_user["role"]},
    )

    background_tasks.add_task(
        notify_account_event,
        user_id=user_id,
        title="Welcome to EduScholar AI",
        message=(
            "Your student account has been created. Complete your student profile "
            "to receive matching scholarship alerts and deadline reminders."
        ),
        event_key="registered",
        link="/student/profile",
    )

    return serialize_user(new_user)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate and issue JWT tokens",
    description="Verify email and password (Argon2) and return access and refresh JWTs.",
    responses={
        401: {"description": "Invalid email or password"},
        403: {"description": "Account is inactive"},
    },
)
def login_user(login_data: UserLogin, request: Request):
    enforce_rate_limit(
        scope="auth_login",
        identifier=get_client_ip(request),
        max_requests=settings.RATE_LIMIT_LOGIN_MAX,
    )

    user = get_user_by_email(login_data.email)

    if not user or not verify_password(
        login_data.password,
        user["hashed_password"],
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    user_id = str(user["_id"])
    role = user["role"]

    return TokenResponse(
        access_token=create_access_token(user_id, role),
        refresh_token=create_refresh_token(user_id, role),
    )


@router.post(
    "/refresh",
    response_model=AccessTokenResponse,
    summary="Refresh access token",
    description="Validate a refresh JWT and issue a new access token.",
)
def refresh_access_token(payload: RefreshTokenRequest):
    try:
        token_data = decode_token(
            payload.refresh_token,
            expected_type="refresh",
        )
        user_id = token_data.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    return AccessTokenResponse(
        access_token=create_access_token(str(user["_id"]), user["role"]),
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current authenticated user",
    description="Return profile metadata for the user identified by the Bearer access token.",
    responses={401: {"description": "Missing, invalid, or expired access token"}},
)
def get_me(current_user: dict = Depends(get_current_user)):

    return serialize_user(current_user)
