import unittest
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
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.user import User
from app.services.tabular_graph import build_tabular_graph

# Mimics the extractor's output for a DCET-style sheet (column A empty,
# a cell with line breaks, trailing empty cells).
DCET_TEXT = "\n".join(
    [
        "Sheet: AllPages",
        " | Seat Type: Rest Of karnataka Cut-Off Ranks |  |  |",
        " |  | College: E001 Visvesvaraya College of Engineering, Bangalore |  |",
        " | Course Name |  | 1G |  | 2AG |  | GM |",
        " | ARTIFICIAL\nINTELLIGENCE\nAND DATA\nSCIENCE |  | -- |  | 242 |  | 127 |",
        " | CIVIL\nENGINEERING |  | -- |  | 1231 |  | 900 |",
        " |  | College: E002 Govt. SKSJT Institute, Bangalore |  |",
        " | Course Name |  | 1G |  | 2AG |  | GM |",
        " | CIVIL\nENGINEERING |  | -- |  | 4500 |  | 3000 |",
    ]
)


class TabularGraphBuilderTests(unittest.TestCase):
    def test_grouped_sheet_becomes_seat_college_course_graph(self):
        nodes, edges = build_tabular_graph(DCET_TEXT)
        by_type = {}
        for node in nodes:
            by_type.setdefault(node["entity_type"], []).append(node["label"])
        self.assertEqual(len(by_type["Seat Type"]), 1)
        self.assertEqual(len(by_type["College"]), 2)
        self.assertCountEqual(
            by_type["Course"],
            ["ARTIFICIAL INTELLIGENCE AND DATA SCIENCE", "CIVIL ENGINEERING"],
        )
        offers = [e for e in edges if e["relationship_type"] == "offers"]
        self.assertEqual(len(offers), 3)
        self.assertIn("2AG: 242", offers[0]["description"])
        self.assertIn("GM: 127", offers[0]["description"])

    def test_plain_table_links_first_column_to_text_columns(self):
        nodes, edges = build_tabular_graph(
            "name | city | dept | marks\nAsha | Pune | CSE | 91\nRavi | Delhi | ECE | 78"
        )
        self.assertEqual({n["label"] for n in nodes}, {"Asha", "Pune", "CSE", "Ravi", "Delhi", "ECE"})
        self.assertEqual({e["relationship_type"] for e in edges}, {"city", "dept"})


class TabularGraphApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False
        )
        with self.session_factory() as db:
            self.user = User(email="t@example.invalid", username="tab", password_hash="x")
            db.add(self.user)
            db.flush()
            document = Document(
                user_id=self.user.id,
                filename="cutoffs.xlsx",
                stored_path="1/cutoffs.xlsx",
                content_type="application/vnd.ms-excel",
                size_bytes=10,
                status="processed",
                extracted_text=DCET_TEXT,
            )
            db.add(document)
            db.flush()
            db.add(DocumentChunk(document_id=document.id, chunk_index=0, content=DCET_TEXT))
            db.commit()
            self.document_id = document.id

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

    def test_spreadsheet_graph_is_built_without_calling_gemini(self):
        with patch(
            "app.services.gemini_service.generate_structured_response",
            side_effect=AssertionError("Gemini must not be called for spreadsheets"),
        ):
            response = self.client.post(
                f"/api/documents/{self.document_id}/knowledge-graph", json={}
            )
        self.assertEqual(response.status_code, 200, response.text)
        graph = response.json()
        self.assertEqual(len(graph["nodes"]), 5)
        self.assertEqual({n["type"] for n in graph["nodes"]}, {"Seat Type", "College", "Course"})
        again = self.client.get(f"/api/documents/{self.document_id}/knowledge-graph")
        self.assertEqual(again.status_code, 200)
        self.assertEqual(len(again.json()["edges"]), len(graph["edges"]))


if __name__ == "__main__":
    unittest.main()
