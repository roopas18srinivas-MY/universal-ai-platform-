import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
from app.services import video_service


class VideoApiTests(unittest.TestCase):
    WEBM_HEADER = b"\x1a\x45\xdf\xa3" + b"test webm payload"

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
                email="video-user@example.invalid",
                username="videouser",
                password_hash="test-hash",
            )
            self.other_user = User(
                email="video-other@example.invalid",
                username="videoother",
                password_hash="test-hash",
            )
            db.add_all([self.user, self.other_user])
            db.commit()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.upload_dir_patch = patch(
            "app.services.video_service.settings.upload_dir",
            Path(self.temp_dir.name),
        )
        self.upload_dir_patch.start()

        # Fixed storyboard so no test depends on the live Gemini API.
        # A 60-second video requires at least 4 slides (see _slide_plan).
        storyboard = video_service._GeneratedStoryboard(
            slides=[
                video_service._GeneratedSlide(
                    title="What is a data structure?",
                    narration="A data structure organizes data so programs can use it efficiently.",
                ),
                video_service._GeneratedSlide(
                    title="Common data structures",
                    narration="Arrays, lists, stacks and queues are described in verified course materials.",
                ),
                video_service._GeneratedSlide(
                    title="A simple example",
                    narration="A stack adds and removes items from the same end, like a pile of plates.",
                ),
                video_service._GeneratedSlide(
                    title="Recap",
                    narration="Choosing the right structure makes programs faster and simpler.",
                ),
            ]
        )
        storyboard_patch = patch(
            "app.services.video_service.generate_structured_response",
            return_value=storyboard,
        )
        storyboard_patch.start()
        self.addCleanup(storyboard_patch.stop)

        def override_get_db():
            with self.session_factory() as db:
                yield db

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()
        self.upload_dir_patch.stop()
        self.temp_dir.cleanup()
        self.engine.dispose()

    def _create_project(self):
        return self.client.post(
            "/api/video/projects",
            json={
                "topic": "Data structures",
                "level": "Beginner",
                "language": "English",
                "duration_seconds": 60,
            },
        )

    def test_create_render_list_playback_and_delete_video(self):
        created = self._create_project()
        self.assertEqual(created.status_code, 201, created.text)
        project = created.json()
        project_id = project["id"]
        self.assertEqual(project["status"], "awaiting_render")
        self.assertEqual(len(project["storyboard"]), 4)
        self.assertIn("verified course materials", project["storyboard"][1]["narration"])

        rendered = self.client.put(
            f"/api/video/projects/{project_id}/render",
            files={"file": ("lesson.webm", self.WEBM_HEADER, "video/webm")},
        )
        self.assertEqual(rendered.status_code, 200, rendered.text)
        self.assertEqual(rendered.json()["status"], "ready")
        self.assertEqual(rendered.json()["size_bytes"], len(self.WEBM_HEADER))

        listing = self.client.get("/api/video/projects")
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertEqual([item["id"] for item in listing.json()], [project_id])

        content = self.client.get(f"/api/video/projects/{project_id}/content")
        self.assertEqual(content.status_code, 200, content.text)
        self.assertEqual(content.content, self.WEBM_HEADER)

        deleted = self.client.delete(f"/api/video/projects/{project_id}")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(
            self.client.get(f"/api/video/projects/{project_id}").status_code,
            404,
        )

    def test_slide_narration_returns_audio_and_is_private(self):
        project_id = self._create_project().json()["id"]
        with patch(
            "app.services.video_service.synthesize_speech",
            return_value=b"RIFFfake-wav",
        ) as speech:
            spoken = self.client.post(f"/api/video/projects/{project_id}/narration/1")
            self.assertEqual(spoken.status_code, 200, spoken.text)
            self.assertEqual(spoken.headers["content-type"], "audio/wav")
            self.assertEqual(spoken.content, b"RIFFfake-wav")
            self.assertIn("verified course materials", speech.call_args.args[0])

            missing = self.client.post(f"/api/video/projects/{project_id}/narration/99")
            self.assertEqual(missing.status_code, 404, missing.text)

            app.dependency_overrides[get_current_user] = lambda: self.other_user
            other = self.client.post(f"/api/video/projects/{project_id}/narration/0")
            self.assertEqual(other.status_code, 404, other.text)
        self.assertEqual(speech.call_count, 1)

    def test_video_projects_are_private_and_uploads_are_validated(self):
        project_id = self._create_project().json()["id"]
        invalid = self.client.put(
            f"/api/video/projects/{project_id}/render",
            files={"file": ("lesson.mp4", b"not a video", "video/mp4")},
        )
        self.assertEqual(invalid.status_code, 415, invalid.text)

        app.dependency_overrides[get_current_user] = lambda: self.other_user
        self.assertEqual(
            self.client.get(f"/api/video/projects/{project_id}").status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/api/video/projects/{project_id}/content").status_code,
            404,
        )

    def test_rejects_empty_or_invalid_render_and_requires_authentication(self):
        project_id = self._create_project().json()["id"]
        empty = self.client.put(
            f"/api/video/projects/{project_id}/render",
            files={"file": ("empty.webm", b"", "video/webm")},
        )
        self.assertEqual(empty.status_code, 422, empty.text)

        malformed = self.client.put(
            f"/api/video/projects/{project_id}/render",
            files={"file": ("invalid.webm", b"not a WebM", "video/webm")},
        )
        self.assertEqual(malformed.status_code, 422, malformed.text)

        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get("/api/video/projects").status_code, 401)

    def test_rejects_render_above_configured_limit(self):
        project_id = self._create_project().json()["id"]
        with patch.object(video_service, "MAX_RENDER_BYTES", 8):
            oversized = self.client.put(
                f"/api/video/projects/{project_id}/render",
                files={
                    "file": (
                        "large.webm",
                        self.WEBM_HEADER,
                        "video/webm",
                    )
                },
            )
        self.assertEqual(oversized.status_code, 413, oversized.text)
        self.assertEqual(
            list((Path(self.temp_dir.name) / "videos").glob("*.part")),
            [],
        )