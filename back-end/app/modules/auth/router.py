"""Authentication Router."""
import secrets
from typing import Annotated
import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.exceptions import AuthenticationError
from app.core.security import verify_password, create_access_token, get_password_hash
from app.modules.auth.models import User, UserRole
from app.modules.auth.schemas import (
    AdminResetPasswordRequest,
    ChangePasswordRequest,
    GoogleAuthRequest,
    GoogleConfigResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """Register a new customer account with default CUSTOMER role."""
    clean_email = payload.email.strip().lower()
    query = select(User).where(User.email == clean_email)
    result = await db.execute(query)
    existing = result.scalar_one_or_none()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    clean_name = payload.full_name.strip()
    if len(clean_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid full name.",
        )

    if len(payload.password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters long.",
        )

    new_user = User(
        email=clean_email,
        password_hash=get_password_hash(payload.password),
        full_name=clean_name,
        phone=payload.phone.strip() if payload.phone else None,
        role=UserRole.CUSTOMER.value,
        is_active=True,
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)

    token_data = {
        "sub": new_user.id,
        "email": new_user.email,
        "role": new_user.role,
        "name": new_user.full_name,
    }
    access_token = create_access_token(data=token_data)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(new_user),
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """Authenticate with username/email and password to receive a JWT access token."""
    identifier = payload.email.strip().lower()
    query = select(User).where(func.lower(User.email) == identifier)
    result = await db.execute(query)
    user = result.scalar_one_or_none()

    if not user or not verify_password(payload.password, user.password_hash):
        raise AuthenticationError("Invalid email or password.")

    if not user.is_active:
        raise AuthenticationError("This user account has been disabled.")

    token_data = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "name": user.full_name,
    }
    access_token = create_access_token(data=token_data)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.get("/google/config", response_model=GoogleConfigResponse)
async def get_google_auth_config():
    """Expose runtime Google OAuth client ID so frontend needs no rebuild when configured."""
    cid = (settings.GOOGLE_CLIENT_ID or "").strip() or None
    return GoogleConfigResponse(enabled=bool(cid), client_id=cid)


@router.post("/google", response_model=TokenResponse)
async def login_or_register_with_google(
    payload: GoogleAuthRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Verify a Google Identity Services ID token and sign in or create a CUSTOMER user."""
    expected_client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    if not expected_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured on this server.",
        )

    credential = payload.credential.strip()
    if not credential:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Google credential token.",
        )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": credential},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not verify Google token: {exc}",
        ) from exc

    if resp.status_code != 200:
        raise AuthenticationError("Invalid or expired Google sign-in token.")

    info = resp.json()
    if info.get("iss") not in ("https://accounts.google.com", "accounts.google.com"):
        raise AuthenticationError("Invalid Google token issuer.")
    if info.get("aud") != expected_client_id:
        raise AuthenticationError("Google token audience mismatch.")
    if str(info.get("email_verified", "")).lower() != "true":
        raise AuthenticationError("Google email address is not verified.")

    clean_email = (info.get("email") or "").strip().lower()
    if not clean_email:
        raise AuthenticationError("Google account did not provide an email address.")

    result = await db.execute(select(User).where(User.email == clean_email))
    user = result.scalar_one_or_none()

    if user is None:
        raw_name = (info.get("name") or clean_email.split("@")[0]).strip()
        clean_name = raw_name if len(raw_name) >= 2 else clean_email.split("@")[0]
        user = User(
            email=clean_email,
            password_hash=get_password_hash(secrets.token_urlsafe(32)),
            full_name=clean_name[:150],
            phone=None,
            role=UserRole.CUSTOMER.value,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    elif not user.is_active:
        raise AuthenticationError("This user account has been disabled.")

    token_data = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "name": user.full_name,
    }
    access_token = create_access_token(data=token_data)
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
async def get_my_profile(
    current_user: Annotated[User, Depends(get_current_user)]
):
    """Get the currently authenticated user's profile."""
    return UserResponse.model_validate(current_user)


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Change the currently authenticated user's own password."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    new_pw = payload.new_password or ""
    if len(new_pw) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 6 characters long.",
        )
    current_user.password_hash = get_password_hash(new_pw)
    await db.commit()
    return {"message": "Password updated successfully."}


@router.post("/reset-password")
async def reset_user_password(
    payload: AdminResetPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Founder/admin endpoint to reset another account's password by username or email."""
    if current_user.role not in (UserRole.FOUNDER.value, UserRole.SUPER_ADMIN.value):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only founders or admins can reset user passwords.",
        )
    identifier = (payload.identifier or "").strip().lower()
    if not identifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email is required.",
        )
    new_pw = payload.new_password or ""
    if len(new_pw) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 6 characters long.",
        )
    res = await db.execute(select(User).where(func.lower(User.email) == identifier))
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No user found matching '{payload.identifier.strip()}'.",
        )
    target.password_hash = get_password_hash(new_pw)
    await db.commit()
    return {"message": f"Password reset successfully for {target.email}."}

