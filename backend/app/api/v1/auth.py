"""Authentication, session, password, and super-admin account endpoints."""

import hmac
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Query, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import DbSession, get_current_user, require_roles
from app.core.config import settings
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_csrf_token,
    new_refresh_token,
    verify_csrf_token,
    verify_password_or_dummy,
)
from app.models.public import AuditLog
from app.models.user import RefreshSession, Role, User
from app.schemas.auth import (
    CsrfResponse,
    LoginRequest,
    PasswordChangeRequest,
    TokenResponse,
    UserActiveUpdate,
    UserCreateRequest,
    UserRead,
    UserUpdateRequest,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
REFRESH_COOKIE = "crac_refresh"
CSRF_COOKIE = "crac_csrf"
CSRF_HEADER = "X-CSRF-Token"
SuperAdmin = Annotated[User, Depends(require_roles(Role.SUPER_ADMIN))]


def _new_refresh_session(
    db: Session,
    user: User,
    token: str,
    family_id: UUID | None = None,
) -> RefreshSession:
    refresh_session = RefreshSession(
        user_id=user.id,
        family_id=family_id or uuid4(),
        token_hash=hash_refresh_token(token),
        expires_at=datetime.now(UTC)
        + timedelta(days=settings.jwt_refresh_token_days),
    )
    db.add(refresh_session)
    db.flush()
    return refresh_session


def _set_auth_cookies(
    response: Response, refresh_token: str, csrf_token: str
) -> None:
    response.headers["Cache-Control"] = "no-store"
    secure = settings.app_env.lower() != "development"
    max_age = settings.jwt_refresh_token_days * 24 * 60 * 60
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=csrf_token,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/api/v1/auth",
    )


def _clear_auth_cookies(response: Response) -> None:
    secure = settings.app_env.lower() != "development"
    response.delete_cookie(
        key=REFRESH_COOKIE,
        path="/api/v1/auth",
        secure=secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        key=CSRF_COOKIE,
        path="/api/v1/auth",
        secure=secure,
        httponly=True,
        samesite="lax",
    )


def _new_token_response(
    user: User, session_id: UUID, csrf_token: str
) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user, session_id),
        expires_in=settings.jwt_access_token_minutes * 60,
        user=UserRead.model_validate(user),
        csrf_token=csrf_token,
    )


def _csrf_is_valid(
    csrf_cookie: str | None,
    csrf_header: str | None,
    session_id: UUID,
) -> bool:
    return bool(
        csrf_cookie
        and csrf_header
        and hmac.compare_digest(csrf_cookie, csrf_header)
        and verify_csrf_token(csrf_cookie, session_id)
    )


def _revoke_family(db: Session, family_id: UUID, now: datetime) -> None:
    db.execute(
        update(RefreshSession)
        .where(
            RefreshSession.family_id == family_id,
            RefreshSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    response: Response,
    db: DbSession,
) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    password_is_valid = verify_password_or_dummy(
        body.password,
        user.password_hash if user is not None else None,
    )
    if user is None or not user.is_active or not password_is_valid:
        raise HTTPException(
            status_code=401,
            detail="Email or password is incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    refresh_token = new_refresh_token()
    refresh_session = _new_refresh_session(db, user, refresh_token)
    db.commit()
    csrf_token = new_csrf_token(refresh_session.id)
    _set_auth_cookies(response, refresh_token, csrf_token)
    return _new_token_response(user, refresh_session.id, csrf_token)


@router.get("/csrf", response_model=CsrfResponse)
def get_csrf_token(
    response: Response,
    db: DbSession,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias=CSRF_COOKIE)] = None,
) -> CsrfResponse:
    response.headers["Cache-Control"] = "no-store"
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh session is not valid.")
    session = db.scalar(
        select(RefreshSession).where(
            RefreshSession.token_hash == hash_refresh_token(refresh_token)
        )
    )
    if (
        session is None
        or session.revoked_at is not None
        or session.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC)
        or not csrf_cookie
        or not _csrf_is_valid(csrf_cookie, csrf_cookie, session.id)
    ):
        raise HTTPException(status_code=401, detail="Refresh session is not valid.")
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Refresh session is not valid.")
    return CsrfResponse(csrf_token=csrf_cookie)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    response: Response,
    db: DbSession,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias=CSRF_COOKIE)] = None,
    csrf_header: Annotated[str | None, Header(alias=CSRF_HEADER)] = None,
) -> TokenResponse:
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh session is not valid.")

    session = db.scalar(
        select(RefreshSession)
        .where(RefreshSession.token_hash == hash_refresh_token(refresh_token))
        .with_for_update()
    )
    if session is None:
        raise HTTPException(status_code=401, detail="Refresh session is not valid.")
    if not _csrf_is_valid(csrf_cookie, csrf_header, session.id):
        raise HTTPException(status_code=403, detail="CSRF validation failed.")

    now = datetime.now(UTC)
    if session.revoked_at is not None:
        _revoke_family(db, session.family_id, now)
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh session is not valid.")
    if session.expires_at.replace(tzinfo=UTC) <= now:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh session has expired.")

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        _revoke_family(db, session.family_id, now)
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh session is not valid.")

    next_refresh_token = new_refresh_token()
    session.revoked_at = now
    next_session = _new_refresh_session(
        db,
        user,
        next_refresh_token,
        family_id=session.family_id,
    )
    db.commit()
    csrf_token = new_csrf_token(next_session.id)
    _set_auth_cookies(
        response,
        next_refresh_token,
        csrf_token,
    )
    return _new_token_response(user, next_session.id, csrf_token)


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    db: DbSession,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias=CSRF_COOKIE)] = None,
    csrf_header: Annotated[str | None, Header(alias=CSRF_HEADER)] = None,
) -> Response:
    if refresh_token:
        session = db.scalar(
            select(RefreshSession)
            .where(RefreshSession.token_hash == hash_refresh_token(refresh_token))
            .with_for_update()
        )
        if session is not None:
            if not _csrf_is_valid(csrf_cookie, csrf_header, session.id):
                raise HTTPException(status_code=403, detail="CSRF validation failed.")
            _revoke_family(db, session.family_id, datetime.now(UTC))
            db.commit()
    _clear_auth_cookies(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserRead)
def current_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    return user


@router.post("/password-change", status_code=204)
def change_password(
    body: PasswordChangeRequest,
    response: Response,
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
) -> Response:
    if not verify_password_or_dummy(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=422,
            detail="New password must differ from the current password.",
        )

    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = datetime.now(UTC)
    db.execute(
        update(RefreshSession)
        .where(
            RefreshSession.user_id == user.id,
            RefreshSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    db.commit()
    _clear_auth_cookies(response)
    response.status_code = 204
    return response


@router.get("/users", response_model=list[UserRead])
def list_users(
    db: DbSession,
    _: SuperAdmin,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[User]:
    return list(
        db.scalars(select(User).order_by(User.email).offset(offset).limit(limit))
    )


@router.post("/users", response_model=UserRead, status_code=201)
def create_user(
    body: UserCreateRequest,
    db: DbSession,
    _: SuperAdmin,
) -> User:
    user = User(
        email=str(body.email).lower(),
        password_hash=hash_password(body.password),
        role=body.role.value,
    )
    db.add(user)
    try:
        db.flush()
        db.add(
            AuditLog(
                actor_id=_.id,
                action="user.account.created",
                entity_type="user",
                entity_id=user.id,
                summary=f"Account created with role {body.role.value}",
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from None
    db.refresh(user)
    return user


@router.patch("/users/{user_id}/active", response_model=UserRead)
def set_user_active(
    user_id: UUID,
    body: UserActiveUpdate,
    db: DbSession,
    actor: SuperAdmin,
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User was not found.")
    if user.id == actor.id and not body.is_active:
        raise HTTPException(status_code=409, detail="You cannot deactivate your own account.")

    user.is_active = body.is_active
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="user.account.activated" if body.is_active else "user.account.deactivated",
            entity_type="user",
            entity_id=user.id,
            summary="Account activated" if body.is_active else "Account deactivated",
        )
    )
    if not body.is_active:
        db.execute(
            update(RefreshSession)
            .where(
                RefreshSession.user_id == user.id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user(
    user_id: UUID,
    body: UserUpdateRequest,
    db: DbSession,
    actor: SuperAdmin,
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User was not found.")

    if user.id == actor.id:
        if body.is_active is False:
            raise HTTPException(
                status_code=409, detail="You cannot deactivate your own account."
            )
        if body.role is not None and body.role.value != user.role:
            raise HTTPException(
                status_code=409, detail="You cannot change your own role."
            )
    elif Role(user.role) is Role.SUPER_ADMIN:
        raise HTTPException(
            status_code=403, detail="Another super-admin account cannot be modified here."
        )

    revoke_sessions = False
    if body.email is not None and body.email != user.email:
        user.email = str(body.email).lower()
    if body.role is not None and body.role.value != user.role:
        user.role = body.role.value
        revoke_sessions = True
    if body.is_active is not None and body.is_active != user.is_active:
        user.is_active = body.is_active
        if not body.is_active:
            revoke_sessions = True
    if body.password is not None:
        user.password_hash = hash_password(body.password)
        user.password_changed_at = datetime.now(UTC)
        revoke_sessions = True

    try:
        db.flush()
        db.add(
            AuditLog(
                actor_id=actor.id,
                action="user.account.updated",
                entity_type="user",
                entity_id=user.id,
                summary=f"Account updated ({user.email})",
            )
        )
        if revoke_sessions:
            db.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.user_id == user.id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=datetime.now(UTC))
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="An account with this email already exists."
        ) from None
    db.refresh(user)
    return user


@router.delete("/users/{user_id}", status_code=204)
def delete_user(
    user_id: UUID,
    db: DbSession,
    actor: SuperAdmin,
) -> Response:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User was not found.")
    if user.id == actor.id:
        raise HTTPException(status_code=409, detail="You cannot delete your own account.")
    if Role(user.role) is Role.SUPER_ADMIN:
        raise HTTPException(
            status_code=403, detail="Super-admin accounts cannot be deleted."
        )

    email = user.email
    db.delete(user)
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="user.account.deleted",
            entity_type="user",
            entity_id=user_id,
            summary=f"Account deleted ({email})",
        )
    )
    db.commit()
    return Response(status_code=204)