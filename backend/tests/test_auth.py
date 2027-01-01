from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.cli import create_initial_super_admin
from app.core.config import settings
from app.core.security import JWT_ISSUER, hash_password
from app.models.user import RefreshSession, Role, User

TEST_PASSWORD = "LocalTest-Passphrase-2030"
AUTH_BASE = "/api/v1/auth"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def seed_user(
    session_factory: sessionmaker[Any],
    role: Role,
    email: str,
    password_hash: str | None = None,
) -> User:
    with session_factory() as db:
        user = User(
            email=email,
            password_hash=password_hash or hash_password(TEST_PASSWORD),
            role=role.value,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


async def new_client(app) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    )


@pytest.mark.anyio
async def test_login_and_current_user_support_every_role(auth_context) -> None:
    app, session_factory = auth_context
    password_hash = hash_password(TEST_PASSWORD)

    for role in Role:
        user = seed_user(
            session_factory,
            role,
            f"{role.value}@example.org",
            password_hash,
        )
        async with await new_client(app) as client:
            login = await client.post(
                f"{AUTH_BASE}/login",
                json={
                    "email": user.email.upper(),
                    "password": TEST_PASSWORD,
                },
            )
            assert login.status_code == 200
            assert login.json()["user"]["role"] == role.value
            assert "refresh_token" not in login.json()
            assert login.cookies.get("crac_refresh")
            assert login.headers["set-cookie"].lower().find("httponly") >= 0

            response = await client.get(
                f"{AUTH_BASE}/me",
                headers={"Authorization": f"Bearer {login.json()['access_token']}"},
            )
            assert response.status_code == 200
            assert response.json()["id"] == str(user.id)
            assert response.json()["role"] == role.value


@pytest.mark.anyio
async def test_missing_and_expired_access_tokens_are_rejected(auth_context) -> None:
    app, _ = auth_context
    now = datetime.now(UTC)
    expired_token = jwt.encode(
        {
            "sub": str(uuid4()),
            "sid": str(uuid4()),
            "jti": "expired-test-token",
            "token_type": "access",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
            "iss": JWT_ISSUER,
        },
        settings.secret_key.get_secret_value(),
        algorithm="HS256",
    )
    async with await new_client(app) as client:
        missing = await client.get(f"{AUTH_BASE}/me")
        expired = await client.get(
            f"{AUTH_BASE}/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        )

    assert missing.status_code == 401
    assert expired.status_code == 401


@pytest.mark.anyio
async def test_refresh_rotates_tokens_and_reuse_revokes_the_family(auth_context) -> None:
    app, session_factory = auth_context
    user = seed_user(session_factory, Role.STUDENT, "student@example.org")
    async with await new_client(app) as client:
        login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": user.email, "password": TEST_PASSWORD},
        )
        old_refresh = login.cookies["crac_refresh"]
        old_csrf = login.cookies["crac_csrf"]
        first_access = login.json()["access_token"]

        rotated = await client.post(
            f"{AUTH_BASE}/refresh",
            headers={"X-CSRF-Token": client.cookies["crac_csrf"]},
        )
        new_refresh = rotated.cookies["crac_refresh"]
        new_access = rotated.json()["access_token"]
        replay = await client.post(
            f"{AUTH_BASE}/refresh",
            headers={
                "Cookie": f"crac_refresh={old_refresh}; crac_csrf={old_csrf}",
                "X-CSRF-Token": old_csrf,
            },
        )
        after_replay = await client.get(
            f"{AUTH_BASE}/me",
            headers={"Authorization": f"Bearer {new_access}"},
        )

    assert login.status_code == 200
    assert rotated.status_code == 200
    assert new_refresh != old_refresh
    assert replay.status_code == 401
    assert after_replay.status_code == 401
    assert first_access != new_access


@pytest.mark.anyio
async def test_csrf_bootstrap_restores_session_after_page_reload(auth_context) -> None:
    app, session_factory = auth_context
    user = seed_user(session_factory, Role.STUDENT, "reload@example.org")
    async with await new_client(app) as client:
        login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": user.email, "password": TEST_PASSWORD},
        )
        cookies = {
            "crac_refresh": login.cookies["crac_refresh"],
            "crac_csrf": login.cookies["crac_csrf"],
        }

    async with await new_client(app) as restored_client:
        restored_client.cookies.update(cookies)
        csrf = await restored_client.get(f"{AUTH_BASE}/csrf")
        refreshed = await restored_client.post(
            f"{AUTH_BASE}/refresh",
            headers={"X-CSRF-Token": csrf.json()["csrf_token"]},
        )

    assert csrf.status_code == 200
    assert refreshed.status_code == 200
    assert refreshed.json()["user"]["id"] == str(user.id)


@pytest.mark.anyio
async def test_expired_refresh_session_is_rejected(auth_context) -> None:
    app, session_factory = auth_context
    user = seed_user(session_factory, Role.STUDENT, "expired@example.org")
    async with await new_client(app) as client:
        login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": user.email, "password": TEST_PASSWORD},
        )
        with session_factory() as db:
            session = db.scalar(
                select(RefreshSession).where(
                    RefreshSession.user_id == user.id,
                    RefreshSession.revoked_at.is_(None),
                )
            )
            assert session is not None
            session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            db.commit()
        response = await client.post(
            f"{AUTH_BASE}/refresh",
            headers={"X-CSRF-Token": client.cookies["crac_csrf"]},
        )

    assert login.status_code == 200
    assert response.status_code == 401


@pytest.mark.anyio
async def test_logout_revokes_access_and_csrf_is_required(auth_context) -> None:
    app, session_factory = auth_context
    user = seed_user(session_factory, Role.STUDENT, "logout@example.org")
    async with await new_client(app) as client:
        login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": user.email, "password": TEST_PASSWORD},
        )
        access_token = login.json()["access_token"]
        csrf = client.cookies["crac_csrf"]
        rejected = await client.post(
            f"{AUTH_BASE}/logout",
            headers={"X-CSRF-Token": "invalid"},
        )
        logged_out = await client.post(
            f"{AUTH_BASE}/logout",
            headers={"X-CSRF-Token": csrf},
        )
        protected = await client.get(
            f"{AUTH_BASE}/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )

    assert rejected.status_code == 403
    assert logged_out.status_code == 204
    assert protected.status_code == 401


@pytest.mark.anyio
async def test_password_change_revokes_sessions_and_replaces_password(auth_context) -> None:
    app, session_factory = auth_context
    user = seed_user(session_factory, Role.TEACHER, "teacher@example.org")
    new_password = "Another-LocalPassphrase-2031"
    async with await new_client(app) as client:
        login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": user.email, "password": TEST_PASSWORD},
        )
        changed = await client.post(
            f"{AUTH_BASE}/password-change",
            json={
                "current_password": TEST_PASSWORD,
                "new_password": new_password,
            },
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        )
        old_session_access = await client.get(
            f"{AUTH_BASE}/me",
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        )
        old_password_login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": user.email, "password": TEST_PASSWORD},
        )
        new_password_login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": user.email, "password": new_password},
        )

    assert changed.status_code == 204
    assert old_session_access.status_code == 401
    assert old_password_login.status_code == 401
    assert new_password_login.status_code == 200


@pytest.mark.anyio
async def test_only_super_admin_can_manage_accounts(auth_context) -> None:
    app, session_factory = auth_context
    password_hash = hash_password(TEST_PASSWORD)
    roles = list(Role)
    users = {
        role: seed_user(
            session_factory,
            role,
            f"{role.value}@roles.example.org",
            password_hash,
        )
        for role in roles
    }

    async with await new_client(app) as client:
        for role in roles:
            user = users[role]
            login = await client.post(
                f"{AUTH_BASE}/login",
                json={"email": user.email, "password": TEST_PASSWORD},
            )
            response = await client.get(
                f"{AUTH_BASE}/users",
                headers={"Authorization": f"Bearer {login.json()['access_token']}"},
            )
            assert response.status_code == (
                200 if role is Role.SUPER_ADMIN else 403
            )

        admin_token = (
            await client.post(
                f"{AUTH_BASE}/login",
                json={
                    "email": users[Role.SUPER_ADMIN].email,
                    "password": TEST_PASSWORD,
                },
            )
        ).json()["access_token"]
        created = await client.post(
            f"{AUTH_BASE}/users",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "email": "new.teacher@example.org",
                "password": "New-TeacherPassphrase-2032",
                "role": Role.TEACHER.value,
            },
        )
        forbidden_role = await client.post(
            f"{AUTH_BASE}/users",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "email": "another.admin@example.org",
                "password": "New-AdminPassphrase-2032",
                "role": Role.SUPER_ADMIN.value,
            },
        )

    assert created.status_code == 201
    assert created.json()["role"] == Role.TEACHER.value
    assert "password_hash" not in created.json()
    assert "password" not in created.json()
    assert forbidden_role.status_code == 422


@pytest.mark.anyio
async def test_super_admin_deactivation_revokes_user_sessions(auth_context) -> None:
    app, session_factory = auth_context
    password_hash = hash_password(TEST_PASSWORD)
    super_admin = seed_user(
        session_factory,
        Role.SUPER_ADMIN,
        "owner@example.org",
        password_hash,
    )
    student = seed_user(
        session_factory,
        Role.STUDENT,
        "deactivate@example.org",
        password_hash,
    )

    async with await new_client(app) as client:
        admin_login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": super_admin.email, "password": TEST_PASSWORD},
        )
        student_login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": student.email, "password": TEST_PASSWORD},
        )
        deactivated = await client.patch(
            f"{AUTH_BASE}/users/{student.id}/active",
            headers={
                "Authorization": f"Bearer {admin_login.json()['access_token']}"
            },
            json={"is_active": False},
        )
        old_access = await client.get(
            f"{AUTH_BASE}/me",
            headers={
                "Authorization": f"Bearer {student_login.json()['access_token']}"
            },
        )
        future_login = await client.post(
            f"{AUTH_BASE}/login",
            json={"email": student.email, "password": TEST_PASSWORD},
        )

    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    assert old_access.status_code == 401
    assert future_login.status_code == 401


def test_bootstrap_super_admin_is_one_time_and_password_is_never_returned(
    auth_context,
) -> None:
    _, session_factory = auth_context
    with session_factory() as db:
        user = create_initial_super_admin(
            db,
            "first.admin@example.org",
            "First-AdminPassphrase-2033",
        )
        assert user.role == Role.SUPER_ADMIN.value
        assert user.password_hash != "First-AdminPassphrase-2033"

        with pytest.raises(ValueError, match="only allowed before"):
            create_initial_super_admin(
                db,
                "second.admin@example.org",
                "Second-AdminPassphrase-2034",
            )


@pytest.mark.anyio
async def test_super_admin_can_update_and_delete_users_with_guards(
    auth_context,
) -> None:
    app, session_factory = auth_context
    password_hash = hash_password(TEST_PASSWORD)
    super_admin = seed_user(
        session_factory,
        Role.SUPER_ADMIN,
        "owner.crud@example.org",
        password_hash,
    )
    target = seed_user(
        session_factory,
        Role.TEACHER,
        "editme@example.org",
        password_hash,
    )
    duplicate = seed_user(
        session_factory,
        Role.STUDENT,
        "taken@example.org",
        password_hash,
    )
    regular_admin = seed_user(
        session_factory,
        Role.ADMIN,
        "admin.crud@example.org",
        password_hash,
    )

    async with await new_client(app) as client:
        owner_token = (
            await client.post(
                f"{AUTH_BASE}/login",
                json={"email": super_admin.email, "password": TEST_PASSWORD},
            )
        ).json()["access_token"]
        admin_token = (
            await client.post(
                f"{AUTH_BASE}/login",
                json={"email": regular_admin.email, "password": TEST_PASSWORD},
            )
        ).json()["access_token"]

        # Non-super-admin cannot update or delete
        forbidden_patch = await client.patch(
            f"{AUTH_BASE}/users/{target.id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"role": Role.ACCOUNTANT.value},
        )
        forbidden_delete = await client.delete(
            f"{AUTH_BASE}/users/{target.id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )

        # Duplicate email rejected
        dup_patch = await client.patch(
            f"{AUTH_BASE}/users/{target.id}",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={"email": duplicate.email},
        )

        # Valid update of email, role, password
        updated = await client.patch(
            f"{AUTH_BASE}/users/{target.id}",
            headers={"Authorization": f"Bearer {owner_token}"},
            json={
                "email": "edited@example.org",
                "role": Role.ACCOUNTANT.value,
                "password": "Updated-AccountPass-2035",
            },
        )
        new_login = await client.post(
            f"{AUTH_BASE}/login",
            json={
                "email": "edited@example.org",
                "password": "Updated-AccountPass-2035",
            },
        )

        # Self delete blocked
        self_delete = await client.delete(
            f"{AUTH_BASE}/users/{super_admin.id}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        # Valid delete removes user
        deleted = await client.delete(
            f"{AUTH_BASE}/users/{target.id}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        after_list = await client.get(
            f"{AUTH_BASE}/users",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

    assert forbidden_patch.status_code == 403
    assert forbidden_delete.status_code == 403
    assert dup_patch.status_code == 409
    assert updated.status_code == 200
    assert updated.json()["email"] == "edited@example.org"
    assert updated.json()["role"] == Role.ACCOUNTANT.value
    assert new_login.status_code == 200
    assert self_delete.status_code == 409
    assert deleted.status_code == 204
    assert all(u["id"] != str(target.id) for u in after_list.json())
