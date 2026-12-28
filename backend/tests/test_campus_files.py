import shutil
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.deps import get_current_user
from app.core.config import settings
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.user import User


class CampusRoomFileAndJoinTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False
        )
        with self.session_factory() as db:
            self.owner = User(email="o@example.invalid", username="owner", password_hash="x")
            self.guest = User(email="g@example.invalid", username="guest", password_hash="x")
            db.add_all([self.owner, self.guest])
            db.commit()

        def override_get_db():
            with self.session_factory() as db:
                yield db

        self.current = self.owner
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)
        self.upload_dir = Path(tempfile.mkdtemp())
        self._old_upload_dir = settings.upload_dir
        settings.upload_dir = self.upload_dir

    def tearDown(self):
        settings.upload_dir = self._old_upload_dir
        shutil.rmtree(self.upload_dir, ignore_errors=True)
        self.client.close()
        app.dependency_overrides.clear()
        self.engine.dispose()

    def test_invite_link_join_approval_then_file_share(self):
        room = self.client.post("/api/campus/rooms", json={"name": "Study group"}).json()
        link = self.client.get(f"/api/campus/rooms/{room['id']}/invite-link").json()["link"]
        code = link.split("join=")[1]

        # Guest opens the link: becomes a join request, cannot chat yet.
        self.current = self.guest
        joined = self.client.post("/api/campus/rooms/join", json={"code": code})
        self.assertEqual(joined.status_code, 200, joined.text)
        self.assertEqual(joined.json()["status"], "requested")
        blocked = self.client.post(
            f"/api/campus/rooms/{room['id']}/files",
            files={"file": ("a.txt", b"hi", "text/plain")},
        )
        self.assertEqual(blocked.status_code, 403, blocked.text)

        # Owner approves; guest can upload and the owner can download.
        self.current = self.owner
        ok = self.client.post(
            f"/api/campus/rooms/{room['id']}/members/{self.guest.id}/approve"
        )
        self.assertEqual(ok.status_code, 200, ok.text)

        self.current = self.guest
        up = self.client.post(
            f"/api/campus/rooms/{room['id']}/files",
            files={"file": ("../notes.pdf", b"PDFDATA", "application/pdf")},
        )
        self.assertEqual(up.status_code, 201, up.text)
        message = up.json()
        self.assertEqual(message["file"]["name"], "notes.pdf")
        self.assertEqual(message["file"]["size"], 7)

        self.current = self.owner
        down = self.client.get(
            f"/api/campus/rooms/{room['id']}/messages/{message['id']}/file"
        )
        self.assertEqual(down.status_code, 200, down.text)
        self.assertEqual(down.content, b"PDFDATA")

    def test_non_member_cannot_download_and_empty_file_rejected(self):
        room = self.client.post("/api/campus/rooms", json={"name": "Private room"}).json()
        up = self.client.post(
            f"/api/campus/rooms/{room['id']}/files",
            files={"file": ("x.txt", b"secret", "text/plain")},
        )
        self.assertEqual(up.status_code, 201, up.text)
        empty = self.client.post(
            f"/api/campus/rooms/{room['id']}/files",
            files={"file": ("e.txt", b"", "text/plain")},
        )
        self.assertEqual(empty.status_code, 422, empty.text)

        self.current = self.guest
        denied = self.client.get(
            f"/api/campus/rooms/{room['id']}/messages/{up.json()['id']}/file"
        )
        self.assertEqual(denied.status_code, 404, denied.text)


if __name__ == "__main__":
    unittest.main()
