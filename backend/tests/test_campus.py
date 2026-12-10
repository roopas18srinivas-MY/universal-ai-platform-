import unittest
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.deps import get_current_user
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.user import User


class CampusApiTests(unittest.TestCase):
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
        with self.session_factory() as db:
            self.user = User(
                email="campus-user@example.invalid",
                username="campususer",
                password_hash="test-hash",
            )
            self.admin = User(
                email="campus-admin@example.invalid",
                username="campusadmin",
                password_hash="test-hash",
                is_admin=True,
            )
            db.add_all([self.user, self.admin])
            db.commit()

        def override_get_db():
            with self.session_factory() as db:
                yield db

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()
        self.engine.dispose()

    def test_requires_authentication_and_admin_for_content_changes(self):
        app.dependency_overrides.pop(get_current_user)
        response = self.client.get("/api/campus/info")
        self.assertEqual(response.status_code, 401, response.text)

        app.dependency_overrides[get_current_user] = lambda: self.user
        response = self.client.post(
            "/api/campus/admin/announcements",
            json={"title": "Notice", "body": "Details"},
        )
        self.assertEqual(response.status_code, 403, response.text)

    def test_admin_can_manage_campus_content_and_users_see_published_only(self):
        app.dependency_overrides[get_current_user] = lambda: self.admin
        info = self.client.put(
            "/api/campus/admin/info",
            json={
                "name": "Example University",
                "website_url": "https://example.invalid",
                "resources": [
                    {"label": "Library", "url": "https://example.invalid/library"}
                ],
            },
        )
        self.assertEqual(info.status_code, 200, info.text)
        self.assertEqual(info.json()["name"], "Example University")
        self.assertEqual(len(info.json()["resources"]), 1)

        department = self.client.post(
            "/api/campus/admin/departments",
            json={"name": "Computer Science", "location": "Building A"},
        )
        self.assertEqual(department.status_code, 201, department.text)
        department_id = department.json()["id"]

        announcement = self.client.post(
            "/api/campus/admin/announcements",
            json={"title": "Welcome", "body": "Welcome to campus."},
        )
        self.assertEqual(announcement.status_code, 201, announcement.text)
        announcement_id = announcement.json()["id"]

        starts_at = datetime.now(timezone.utc) + timedelta(days=1)
        event = self.client.post(
            "/api/campus/admin/events",
            json={
                "title": "Open Day",
                "description": "Visit the campus.",
                "starts_at": starts_at.isoformat(),
                "is_published": True,
            },
        )
        self.assertEqual(event.status_code, 201, event.text)
        event_id = event.json()["id"]
        past_event = self.client.post(
            "/api/campus/admin/events",
            json={
                "title": "Past Open Day",
                "description": "Already happened.",
                "starts_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
                "is_published": True,
            },
        )
        self.assertEqual(past_event.status_code, 201, past_event.text)

        app.dependency_overrides[get_current_user] = lambda: self.user
        self.assertEqual(len(self.client.get("/api/campus/departments").json()), 1)
        self.assertEqual(self.client.get("/api/campus/announcements").json(), [])
        self.assertEqual(
            self.client.get(
                f"/api/campus/announcements/{announcement_id}"
            ).status_code,
            404,
        )
        self.assertEqual(len(self.client.get("/api/campus/events").json()), 1)

        app.dependency_overrides[get_current_user] = lambda: self.admin
        self.assertEqual(len(self.client.get("/api/campus/events").json()), 2)
        published = self.client.put(
            f"/api/campus/admin/announcements/{announcement_id}",
            json={"is_published": True},
        )
        self.assertEqual(published.status_code, 200, published.text)
        self.assertIsNotNone(published.json()["published_at"])

        app.dependency_overrides[get_current_user] = lambda: self.user
        self.assertEqual(len(self.client.get("/api/campus/announcements").json()), 1)

        app.dependency_overrides[get_current_user] = lambda: self.admin
        self.assertEqual(
            self.client.delete(
                f"/api/campus/admin/departments/{department_id}"
            ).status_code,
            204,
        )
        self.assertEqual(
            self.client.delete(f"/api/campus/admin/events/{event_id}").status_code,
            204,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/campus/admin/events/{past_event.json()['id']}"
            ).status_code,
            204,
        )

    def test_rejects_invalid_urls_and_event_times(self):
        app.dependency_overrides[get_current_user] = lambda: self.admin
        invalid_info = self.client.put(
            "/api/campus/admin/info",
            json={"name": "Example", "website_url": "javascript:alert(1)"},
        )
        self.assertEqual(invalid_info.status_code, 422, invalid_info.text)

        starts_at = datetime.now(timezone.utc) + timedelta(days=2)
        ends_at = starts_at - timedelta(hours=1)
        invalid_event = self.client.post(
            "/api/campus/admin/events",
            json={
                "title": "Invalid event",
                "description": "End precedes start.",
                "starts_at": starts_at.isoformat(),
                "ends_at": ends_at.isoformat(),
            },
        )
        self.assertEqual(invalid_event.status_code, 422, invalid_event.text)
