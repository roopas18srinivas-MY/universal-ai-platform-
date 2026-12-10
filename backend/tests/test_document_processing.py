import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine
from pypdf import PdfWriter

import app.models  # noqa: F401
from app.api.deps import get_current_user
from app.core.config import settings
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.document import Document
from app.models.user import User
from app.schemas.knowledge_graph import (
    ExtractedEntity,
    ExtractedRelationship,
    KnowledgeGraphExtraction,
)
from app.utils.text_extraction import ExtractionError, extract_text


class DocumentProcessingApiTests(unittest.TestCase):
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
                email="documents-test@example.invalid",
                username="documentstest",
                password_hash="test-hash",
            )
            self.other_user = User(
                email="documents-other@example.invalid",
                username="documentsother",
                password_hash="test-hash",
            )
            db.add_all([self.user, self.other_user])
            db.commit()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.upload_dir = Path(self.temp_dir.name)
        self.upload_dir_patch = patch.object(settings, "upload_dir", self.upload_dir)
        self.upload_dir_patch.start()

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

    def _upload(self, filename="notes.txt", data=b"First line\nSecond line.", content_type="text/plain"):
        return self.client.post(
            "/api/documents",
            files={"file": (filename, data, content_type)},
        )

    def test_txt_processing_is_persisted_and_idempotent(self):
        uploaded = self._upload()
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        document_id = uploaded.json()["id"]
        self.assertEqual(uploaded.json()["status"], "uploaded")

        processed = self.client.post(f"/api/documents/{document_id}/process")
        self.assertEqual(processed.status_code, 200, processed.text)
        self.assertEqual(processed.json()["document"]["status"], "processed")
        self.assertEqual(processed.json()["document"]["processing_error"], None)
        self.assertEqual(processed.json()["chunk_count"], 1)

        extracted = self.client.get(f"/api/documents/{document_id}/text")
        self.assertEqual(extracted.status_code, 200, extracted.text)
        self.assertEqual(extracted.json()["text"], "First line\nSecond line.")

        repeated = self.client.post(f"/api/documents/{document_id}/process")
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["character_count"], len("First line\nSecond line."))

        with self.session_factory() as db:
            document = db.get(Document, document_id)
            self.assertEqual(document.extracted_text, "First line\nSecond line.")
            self.assertIsNotNone(document.processed_at)

    def test_processed_chunks_feed_the_knowledge_graph(self):
        source = "Ada Lovelace collaborated with Charles Babbage."
        uploaded = self._upload("research.txt", source.encode("utf-8"))
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        document_id = uploaded.json()["id"]
        processed = self.client.post(f"/api/documents/{document_id}/process")
        self.assertEqual(processed.status_code, 200, processed.text)

        extraction = KnowledgeGraphExtraction(
            nodes=[
                ExtractedEntity(
                    name="Ada Lovelace",
                    entity_type="Person",
                    source_text="Ada Lovelace",
                ),
                ExtractedEntity(
                    name="Charles Babbage",
                    entity_type="Person",
                    source_text="Charles Babbage",
                ),
            ],
            edges=[
                ExtractedRelationship(
                    source="Ada Lovelace",
                    target="Charles Babbage",
                    relationship="collaborated with",
                    description=source,
                    source_text=source,
                )
            ],
        )
        with patch(
            "app.services.knowledge_graph_service.gemini_service."
            "generate_structured_response",
            return_value=extraction,
        ):
            graph = self.client.post(
                f"/api/documents/{document_id}/knowledge-graph"
            )
        self.assertEqual(graph.status_code, 200, graph.text)
        self.assertEqual(len(graph.json()["nodes"]), 2)
        self.assertEqual(len(graph.json()["edges"]), 1)

    def test_upload_rejects_empty_unsupported_and_mismatched_mime(self):
        empty = self._upload(data=b"")
        self.assertEqual(empty.status_code, 400)

        unsupported = self._upload(filename="payload.exe", data=b"payload")
        self.assertEqual(unsupported.status_code, 400)

        mismatched = self._upload(content_type="application/json")
        self.assertEqual(mismatched.status_code, 400)

        oversized_data = b"x" * (1024 * 1024 + 1)
        with patch.object(settings, "max_upload_size_mb", 1):
            oversized = self._upload(data=oversized_data)
        self.assertEqual(oversized.status_code, 413)
        self.assertEqual(list(self.upload_dir.rglob("*.txt")), [])

    def test_corrupt_document_status_and_ownership_are_safe(self):
        uploaded = self._upload("broken.docx", b"PK\x03\x04broken", "application/zip")
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        document_id = uploaded.json()["id"]
        failed = self.client.post(f"/api/documents/{document_id}/process")
        self.assertEqual(failed.status_code, 422, failed.text)
        detail = self.client.get(f"/api/documents/{document_id}")
        self.assertEqual(detail.json()["status"], "failed")
        self.assertIn("processing_error", detail.json())
        self.assertEqual(
            self.client.get(f"/api/documents/{document_id}/text").status_code,
            409,
        )

        app.dependency_overrides[get_current_user] = lambda: self.other_user
        self.assertEqual(self.client.get(f"/api/documents/{document_id}").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/documents/{document_id}").status_code, 404)
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get(f"/api/documents").status_code, 401)

    def test_scanned_pdf_upload_reports_ocr_requirement(self):
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        pdf = io.BytesIO()
        writer.write(pdf)

        uploaded = self._upload("scanned.pdf", pdf.getvalue(), "application/pdf")
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        document_id = uploaded.json()["id"]
        processed = self.client.post(f"/api/documents/{document_id}/process")
        self.assertEqual(processed.status_code, 422, processed.text)
        self.assertIn("OCR is required", processed.json()["error"])
        self.assertEqual(
            self.client.get(f"/api/documents/{document_id}").json()["status"],
            "failed",
        )

    def test_list_and_delete_are_user_scoped_and_remove_file(self):
        uploaded = self._upload("../../safe-name.txt")
        self.assertEqual(uploaded.json()["filename"], "safe-name.txt")
        document_id = uploaded.json()["id"]
        self.assertEqual(len(self.client.get("/api/documents").json()), 1)

        app.dependency_overrides[get_current_user] = lambda: self.other_user
        self.assertEqual(self.client.get("/api/documents").json(), [])
        app.dependency_overrides[get_current_user] = lambda: self.user

        stored_file = next(self.upload_dir.rglob("*.txt"))
        self.assertTrue(stored_file.is_file())
        deleted = self.client.delete(f"/api/documents/{document_id}")
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(stored_file.exists())
        with self.session_factory() as db:
            self.assertIsNone(db.scalar(select(Document).where(Document.id == document_id)))


class TextExtractionTests(unittest.TestCase):
    def test_docx_extracts_paragraphs_and_table_cells(self):
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body>
            <w:p><w:r><w:t>Document overview</w:t></w:r></w:p>
            <w:tbl><w:tr>
              <w:tc><w:p><w:r><w:t>Topic</w:t></w:r></w:p></w:tc>
              <w:tc><w:p><w:r><w:t>AI research</w:t></w:r></w:p></w:tc>
            </w:tr></w:tbl>
          </w:body>
        </w:document>"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.docx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("word/document.xml", xml)
            self.assertEqual(
                extract_text(path, "docx"),
                "Document overview\nTopic | AI research",
            )

    def test_xlsx_extracts_sheet_names_and_cells(self):
        workbook = """<?xml version="1.0" encoding="UTF-8"?>
        <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
          <sheets><sheet name="Research" sheetId="1" r:id="rId1"/></sheets>
        </workbook>"""
        relationships = """<?xml version="1.0" encoding="UTF-8"?>
        <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Target="worksheets/sheet1.xml"/>
        </Relationships>"""
        sheet = """<?xml version="1.0" encoding="UTF-8"?>
        <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
          <sheetData>
            <row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>
            <row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>42</v></c></row>
          </sheetData>
        </worksheet>"""
        strings = """<?xml version="1.0" encoding="UTF-8"?>
        <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
          <si><t>Topic</t></si><si><t>Count</t></si><si><t>AI research</t></si>
        </sst>"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.xlsx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("xl/workbook.xml", workbook)
                archive.writestr("xl/_rels/workbook.xml.rels", relationships)
                archive.writestr("xl/worksheets/sheet1.xml", sheet)
                archive.writestr("xl/sharedStrings.xml", strings)
            self.assertEqual(
                extract_text(path, "xlsx"),
                "Sheet: Research\nTopic | Count\nAI research | 42",
            )

    def test_csv_rows_and_scanned_pdf_are_handled(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            path.write_text("Topic,Count\nAI research,42\n", encoding="utf-8")
            self.assertEqual(
                extract_text(path, "csv"),
                "Topic | Count\nAI research | 42",
            )

            path = Path(directory) / "scanned.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=72, height=72)
            with path.open("wb") as file:
                writer.write(file)
            with self.assertRaisesRegex(ExtractionError, "OCR is required"):
                extract_text(path, "pdf")

    def test_corrupt_xlsx_and_empty_workbook_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.xlsx"
            path.write_bytes(b"not a zip file")
            with self.assertRaises(ExtractionError):
                extract_text(path, "xlsx")

            path = Path(directory) / "empty.xlsx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr(
                    "xl/workbook.xml",
                    '<workbook xmlns="http://schemas.openxmlformats.org/'
                    'spreadsheetml/2006/main"><sheets><sheet name="Sheet1" '
                    'sheetId="1" xmlns:r="http://schemas.openxmlformats.org/'
                    'officeDocument/2006/relationships" r:id="rId1"/>'
                    '</sheets></workbook>',
                )
                archive.writestr(
                    "xl/_rels/workbook.xml.rels",
                    '<Relationships xmlns="http://schemas.openxmlformats.org/'
                    'package/2006/relationships"><Relationship Id="rId1" '
                    'Target="worksheets/sheet1.xml"/></Relationships>',
                )
                archive.writestr(
                    "xl/worksheets/sheet1.xml",
                    '<worksheet xmlns="http://schemas.openxmlformats.org/'
                    'spreadsheetml/2006/main"><sheetData/></worksheet>',
                )
            with self.assertRaises(ExtractionError):
                extract_text(path, "xlsx")


if __name__ == "__main__":
    unittest.main()
