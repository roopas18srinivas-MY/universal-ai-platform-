import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.deps import get_current_user
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_graph import KnowledgeGraphEdge, KnowledgeGraphNode
from app.models.user import User
from app.schemas.knowledge_graph import (
    KnowledgeGraphExtraction,
    ExtractedEntity,
    ExtractedRelationship,
)
from app.services import document_service, gemini_service
from app.services.gemini_service import AIResponseError


class KnowledgeGraphApiTests(unittest.TestCase):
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
                email="graph-test@example.invalid",
                username="graphtest",
                password_hash="test-hash",
            )
            db.add(self.user)
            db.flush()
            self.document = self._add_document(db, "processed")
            self.empty_document = self._add_document(db, "processed")
            self.unprocessed_document = self._add_document(db, "uploaded")
            db.add(
                DocumentChunk(
                    document_id=self.document.id,
                    chunk_index=0,
                    content=(
                        "Ada Lovelace, a mathematician, collaborated with "
                        "Charles Babbage on the Analytical Engine."
                    ),
                )
            )
            db.commit()
            self.document_id = self.document.id
            self.empty_document_id = self.empty_document.id
            self.unprocessed_document_id = self.unprocessed_document.id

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

    def _add_document(self, db, status):
        document = Document(
            user_id=self.user.id,
            filename=f"{status}.txt",
            stored_path=f"{self.user.id}/{status}.txt",
            content_type="text/plain",
            size_bytes=1,
            status=status,
        )
        db.add(document)
        db.flush()
        return document

    @staticmethod
    def _valid_extraction():
        evidence = (
            "Ada Lovelace, a mathematician, collaborated with Charles Babbage "
            "on the Analytical Engine."
        )
        return KnowledgeGraphExtraction(
            nodes=[
                ExtractedEntity(
                    name="Ada Lovelace",
                    entity_type="Person",
                    properties={"occupation": "mathematician"},
                    source_text="Ada Lovelace, a mathematician",
                ),
                ExtractedEntity(
                    name="ada lovelace",
                    entity_type="Person",
                    properties={"occupation": "mathematician"},
                    source_text="Ada Lovelace, a mathematician",
                ),
                ExtractedEntity(
                    name="Charles Babbage",
                    entity_type="Person",
                    source_text="Charles Babbage",
                ),
                ExtractedEntity(
                    name="Analytical Engine",
                    entity_type="Technology",
                    source_text="the Analytical Engine",
                ),
            ],
            edges=[
                ExtractedRelationship(
                    source="Ada Lovelace",
                    target="Charles Babbage",
                    relationship="collaborated with",
                    description=evidence,
                    source_text=evidence,
                ),
                ExtractedRelationship(
                    source="ada lovelace",
                    target="Charles Babbage",
                    relationship="collaborated with",
                    description=evidence,
                    source_text=evidence,
                ),
            ],
        )

    def test_generate_retrieve_deduplicate_and_cache_graph(self):
        route = f"/api/documents/{self.document_id}/knowledge-graph"
        with patch(
            "app.services.knowledge_graph_service.gemini_service."
            "generate_structured_response",
            return_value=self._valid_extraction(),
        ) as generate:
            created = self.client.post(route, json={})
            self.assertEqual(created.status_code, 200, created.text)
            body = created.json()
            self.assertEqual(len(body["nodes"]), 3)
            self.assertEqual(len(body["edges"]), 1)
            self.assertEqual(
                body["nodes"][0]["properties"],
                {"occupation": "mathematician"},
            )

            cached = self.client.post(route)
            self.assertEqual(cached.status_code, 200, cached.text)
            self.assertEqual(cached.json()["id"], body["id"])
            generate.assert_called_once()

        retrieved = self.client.get(route)
        self.assertEqual(retrieved.status_code, 200, retrieved.text)
        self.assertEqual(retrieved.json(), body)

        with self.session_factory() as db:
            self.assertEqual(
                db.scalar(
                    select(func.count())
                    .select_from(DocumentChunk)
                    .where(DocumentChunk.document_id == self.document_id)
                ),
                1,
            )
            self.assertEqual(
                db.scalar(select(func.count()).select_from(KnowledgeGraphNode)), 3
            )
            self.assertEqual(
                db.scalar(select(func.count()).select_from(KnowledgeGraphEdge)), 1
            )

    def test_force_regeneration_replaces_existing_graph(self):
        route = f"/api/documents/{self.document_id}/knowledge-graph"
        with patch(
            "app.services.knowledge_graph_service.gemini_service."
            "generate_structured_response",
            side_effect=[self._valid_extraction(), KnowledgeGraphExtraction()],
        ) as generate:
            first = self.client.post(route, json={})
            replacement = self.client.post(route, json={"force": True})

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(replacement.status_code, 200, replacement.text)
        self.assertEqual(replacement.json()["nodes"], [])
        self.assertEqual(replacement.json()["edges"], [])
        self.assertEqual(first.json()["id"], replacement.json()["id"])
        generate.assert_called()

    def test_reprocessing_document_invalidates_old_graph(self):
        route = f"/api/documents/{self.document_id}/knowledge-graph"
        with patch(
            "app.services.knowledge_graph_service.gemini_service."
            "generate_structured_response",
            return_value=self._valid_extraction(),
        ):
            self.assertEqual(self.client.post(route).status_code, 200)

        with self.session_factory() as db:
            document = db.get(Document, self.document_id)
            if document is None:
                self.fail("The test document should still exist.")
            document_service.replace_chunks(
                db, document, ["A different source document."]
            )

        self.assertEqual(self.client.get(route).status_code, 404)

    def test_empty_unprocessed_and_unsupported_ai_output(self):
        empty = self.client.post(
            f"/api/documents/{self.empty_document_id}/knowledge-graph"
        )
        self.assertEqual(empty.status_code, 422)

        unprocessed = self.client.post(
            f"/api/documents/{self.unprocessed_document_id}/knowledge-graph"
        )
        self.assertEqual(unprocessed.status_code, 409)

        invalid = KnowledgeGraphExtraction(
            nodes=[
                ExtractedEntity(
                    name="Ada Lovelace",
                    entity_type="Person",
                    source_text="unsupported source quote",
                )
            ]
        )
        route = f"/api/documents/{self.document_id}/knowledge-graph"
        with patch(
            "app.services.knowledge_graph_service.gemini_service."
            "generate_structured_response",
            return_value=invalid,
        ):
            response = self.client.post(route)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.client.get(route).status_code, 404)

    def test_validation_authentication_and_provider_errors(self):
        route = f"/api/documents/{self.document_id}/knowledge-graph"
        invalid_request = self.client.post(route, json={"force": "not-a-boolean"})
        self.assertEqual(invalid_request.status_code, 422)

        app.dependency_overrides.pop(get_current_user)
        unauthenticated = self.client.get(route)
        self.assertEqual(unauthenticated.status_code, 401)
        app.dependency_overrides[get_current_user] = lambda: self.user

        with patch(
            "app.services.knowledge_graph_service.gemini_service."
            "generate_structured_response",
            side_effect=AIResponseError("The AI service is temporarily unavailable.", 503),
        ):
            unavailable = self.client.post(route)
        self.assertEqual(unavailable.status_code, 503)
        self.assertEqual(self.client.get(route).status_code, 404)


class GeminiStructuredResponseTests(unittest.TestCase):
    def test_parsed_response_is_validated_against_schema(self):
        response = SimpleNamespace(parsed={"nodes": [], "edges": []}, text=None)
        generate_content = Mock(return_value=response)
        client = SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content)
        )
        with patch("app.services.gemini_service._get_client", return_value=client):
            result = gemini_service.generate_structured_response(
                "prompt", KnowledgeGraphExtraction, "system instructions"
            )
        self.assertEqual(result, KnowledgeGraphExtraction())

    def test_json_text_fallback_and_invalid_json_error(self):
        response = SimpleNamespace(parsed=None, text='{"nodes": [], "edges": []}')
        generate_content = Mock(return_value=response)
        client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
        with patch("app.services.gemini_service._get_client", return_value=client):
            result = gemini_service.generate_structured_response(
                "prompt", KnowledgeGraphExtraction, "system instructions"
            )
        self.assertEqual(result, KnowledgeGraphExtraction())
        self.assertEqual(
            generate_content.call_args.kwargs["config"].response_schema,
            KnowledgeGraphExtraction,
        )

        response.text = "not valid json"
        with patch("app.services.gemini_service._get_client", return_value=client):
            with self.assertRaises(AIResponseError) as error:
                gemini_service.generate_structured_response(
                    "prompt", KnowledgeGraphExtraction, "system instructions"
                )
        self.assertEqual(error.exception.status_code, 502)

    def test_provider_failure_uses_safe_error(self):
        client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=Mock(
                    side_effect=RuntimeError("sensitive provider detail")
                )
            )
        )
        with patch("app.services.gemini_service._get_client", return_value=client):
            with self.assertRaises(AIResponseError) as error:
                gemini_service.generate_structured_response(
                    "prompt", KnowledgeGraphExtraction, "system instructions"
                )
        self.assertEqual(error.exception.status_code, 503)
        self.assertNotIn("sensitive provider detail", str(error.exception))


if __name__ == "__main__":
    unittest.main()
