import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.core.config import settings
from app.core.login_rate_limit import LoginAttemptLimiter


class AuthenticationApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False
        )
        self.secret_key_patch = patch.object(
            settings, "secret_key", SecretStr("test-only-auth-secret-key-1234567890")
        )
        self.secret_key_patch.start()

        def override_get_db():
            with self.session_factory() as db:
                yield db

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()
        self.secret_key_patch.stop()
        self.engine.dispose()

    def test_signup_login_and_authenticated_me(self):
        signup = self.client.post(
            "/api/auth/signup",
            json={
                "email": "auth-check@example.invalid",
                "username": "authcheck",
                "password": "TestPassword123",
            },
        )
        self.assertEqual(signup.status_code, 201, signup.text)
        account = signup.json()
        self.assertEqual(account["email"], "auth-check@example.invalid")
        self.assertFalse(account["is_admin"])
        self.assertNotIn("password_hash", account)

        login = self.client.post(
            "/api/auth/login",
            json={
                "identifier": "auth-check@example.invalid",
                "password": "TestPassword123",
            },
        )
        self.assertEqual(login.status_code, 200, login.text)
        self.assertTrue(login.json()["access_token"])

        profile = self.client.get(
            "/api/auth/me",
            headers={"Authorization": "Bearer " + login.json()["access_token"]},
        )
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertEqual(profile.json()["id"], account["id"])

    def test_invalid_credentials_return_401(self):
        response = self.client.post(
            "/api/auth/login",
            json={
                "identifier": "missing-user@example.invalid",
                "password": "SafeProbePassword123",
            },
        )
        self.assertEqual(response.status_code, 401, response.text)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_login_limits_failed_attempts_per_account_and_returns_retry_after(self):
        signup = self.client.post(
            "/api/auth/signup",
            json={
                "email": "rate-limit@example.invalid",
                "username": "ratelimit",
                "password": "TestPassword123",
            },
        )
        self.assertEqual(signup.status_code, 201, signup.text)
        limiter = LoginAttemptLimiter(
            account_limit=2,
            ip_limit=10,
            window_seconds=120,
        )

        with patch("app.api.auth.login_attempt_limiter", limiter):
            for identifier in ("rate-limit@example.invalid", "ratelimit"):
                failed = self.client.post(
                    "/api/auth/login",
                    json={"identifier": identifier, "password": "WrongPassword123"},
                )
                self.assertEqual(failed.status_code, 401, failed.text)

            blocked = self.client.post(
                "/api/auth/login",
                json={
                    "identifier": "rate-limit@example.invalid",
                    "password": "TestPassword123",
                },
            )
            self.assertEqual(blocked.status_code, 429, blocked.text)
            self.assertEqual(blocked.headers["Retry-After"], "120")

    def test_login_rate_limit_expires_after_window(self):
        now = [100.0]
        limiter = LoginAttemptLimiter(
            account_limit=1,
            ip_limit=2,
            window_seconds=10,
            clock=lambda: now[0],
        )
        limiter.record_failure("127.0.0.1", 7, "user@example.invalid")
        self.assertEqual(
            limiter.retry_after("127.0.0.1", 7, "user@example.invalid"),
            10,
        )
        now[0] = 110.0
        self.assertEqual(
            limiter.retry_after("127.0.0.1", 7, "user@example.invalid"),
            0,
        )

    def test_login_rate_limit_is_shared_by_ip_but_not_other_ips(self):
        limiter = LoginAttemptLimiter(
            account_limit=10,
            ip_limit=1,
            window_seconds=30,
        )
        limiter.record_failure("127.0.0.1", None, "first@example.invalid")

        self.assertEqual(
            limiter.retry_after("127.0.0.1", None, "another@example.invalid"),
            30,
        )
        self.assertEqual(
            limiter.retry_after("192.0.2.10", None, "another@example.invalid"),
            0,
        )
