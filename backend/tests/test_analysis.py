import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.deps import get_current_user
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.analysis_dataset import AnalysisDataset
from app.models.user import User
from app.schemas.analysis import DatasetAIAnalysis
from app.services import analysis_service
from app.services.gemini_service import AIResponseError


class AnalysisApiTests(unittest.TestCase):
    CSV = (
        "group,score,visits\n"
        "red,10,1\n"
        "blue,20,2\n"
        "red,30,3\n"
        "red,30,3\n"
        ",not-a-number,4\n"
    )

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
                email="analysis-test@example.invalid",
                username="analysistest",
                password_hash="test-hash",
            )
            self.other_user = User(
                email="analysis-other@example.invalid",
                username="analysisother",
                password_hash="test-hash",
            )
            db.add_all([self.user, self.other_user])
            db.commit()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.upload_dir = Path(self.temp_dir.name)
        self.upload_dir_patch = patch(
            "app.api.analysis.settings.upload_dir", self.upload_dir
        )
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

    def _upload(self, filename="scores.csv", data=None, content_type="text/csv"):
        if data is None:
            data = self.CSV.encode("utf-8")
        return self.client.post(
            "/api/analysis/datasets",
            files={"file": (filename, data, content_type)},
        )

    def test_csv_upload_analysis_preview_cleaning_and_insights(self):
        uploaded = self._upload()
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        dataset = uploaded.json()
        dataset_id = dataset["id"]
        self.assertEqual(dataset["row_count"], 5)
        self.assertEqual(dataset["column_names"], ["group", "score", "visits"])
        self.assertEqual(dataset["status"], "ready")

        preview = self.client.get(
            f"/api/analysis/datasets/{dataset_id}/preview?limit=2"
        )
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["rows"][0]["score"], 10)
        self.assertEqual(preview.json()["total_rows"], 5)

        analysis = self.client.get(f"/api/analysis/datasets/{dataset_id}/analysis")
        self.assertEqual(analysis.status_code, 200, analysis.text)
        report = analysis.json()
        self.assertEqual(report["duplicate_rows"], 1)
        self.assertEqual(report["missing_values"], 1)
        self.assertEqual(report["numerical_columns"], ["score", "visits"])
        score = next(column for column in report["columns"] if column["name"] == "score")
        self.assertEqual(score["invalid_values"], 1)
        self.assertEqual(score["numeric_statistics"]["count"], 4)
        self.assertEqual(score["numeric_statistics"]["mean"], 22.5)
        self.assertEqual(score["numeric_statistics"]["median"], 25)
        self.assertEqual(score["numeric_statistics"]["mode"], [30])
        self.assertEqual(score["numeric_statistics"]["minimum"], 10)
        self.assertEqual(score["numeric_statistics"]["maximum"], 30)
        self.assertAlmostEqual(
            score["numeric_statistics"]["standard_deviation"],
            9.574271077563381,
        )
        self.assertIsNotNone(report["correlations"][0]["value"])

        cleaning = self.client.get(
            f"/api/analysis/datasets/{dataset_id}/cleaning"
        )
        self.assertEqual(cleaning.status_code, 200, cleaning.text)
        self.assertEqual(cleaning.json()["columns_with_missing_values"], ["group"])
        self.assertFalse(cleaning.json()["original_file_modified"])

        insights = self.client.get(
            f"/api/analysis/datasets/{dataset_id}/insights"
        )
        self.assertEqual(insights.status_code, 200, insights.text)
        self.assertTrue(any("duplicate rows" in item for item in insights.json()["insights"]))

        with self.session_factory() as db:
            record = db.get(AnalysisDataset, dataset_id)
            self.assertEqual(record.analysis_metadata["row_count"], 5)
            stored_file = analysis_service.resolve_dataset_path(record)
            self.assertEqual(stored_file.read_text(encoding="utf-8"), self.CSV)

    def test_chart_endpoints_return_actual_values_for_supported_types(self):
        dataset_id = self._upload().json()["id"]
        base = f"/api/analysis/datasets/{dataset_id}/charts"

        bar = self.client.get(base, params={"chart_type": "bar", "column": "group"})
        self.assertEqual(bar.status_code, 200, bar.text)
        self.assertEqual(bar.json()["labels"], ["red", "blue"])
        self.assertEqual(bar.json()["datasets"][0]["data"], [3, 1])

        histogram = self.client.get(
            base, params={"chart_type": "histogram", "column": "score"}
        )
        self.assertEqual(histogram.status_code, 200, histogram.text)
        self.assertEqual(sum(histogram.json()["datasets"][0]["data"]), 4)

        line = self.client.get(
            base, params={"chart_type": "line", "column": "visits"}
        )
        self.assertEqual(line.status_code, 200, line.text)
        self.assertEqual(line.json()["datasets"][0]["data"], [1, 2, 3, 3, 4])

        pie = self.client.get(base, params={"chart_type": "pie", "column": "group"})
        self.assertEqual(pie.status_code, 200, pie.text)
        self.assertEqual(sum(pie.json()["datasets"][0]["data"]), 4)

        scatter = self.client.get(
            base,
            params={
                "chart_type": "scatter",
                "column": "score",
                "second_column": "visits",
            },
        )
        self.assertEqual(scatter.status_code, 200, scatter.text)
        self.assertEqual(len(scatter.json()["datasets"][0]["data"]), 4)

        heatmap = self.client.get(base, params={"chart_type": "heatmap"})
        self.assertEqual(heatmap.status_code, 200, heatmap.text)
        self.assertEqual(len(heatmap.json()["matrix"]), 2)

        invalid = self.client.get(
            base, params={"chart_type": "pie", "column": "score"}
        )
        self.assertEqual(invalid.status_code, 422)

    def test_xlsx_upload_and_analysis(self):
        workbook = """<?xml version="1.0" encoding="UTF-8"?>
        <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
          <sheets><sheet name="Marks" sheetId="1" r:id="rId1"/></sheets>
        </workbook>"""
        relationships = """<?xml version="1.0" encoding="UTF-8"?>
        <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Target="worksheets/sheet1.xml"/>
        </Relationships>"""
        sheet = """<?xml version="1.0" encoding="UTF-8"?>
        <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
          <sheetData>
            <row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>
            <row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>80</v></c></row>
            <row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>90</v></c></row>
          </sheetData>
        </worksheet>"""
        shared_strings = """<?xml version="1.0" encoding="UTF-8"?>
        <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
          <si><t>student</t></si><si><t>score</t></si>
          <si><t>Ada</t></si><si><t>Lin</t></si>
        </sst>"""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("xl/workbook.xml", workbook)
            archive.writestr("xl/_rels/workbook.xml.rels", relationships)
            archive.writestr("xl/worksheets/sheet1.xml", sheet)
            archive.writestr("xl/sharedStrings.xml", shared_strings)

        uploaded = self._upload(
            "marks.xlsx",
            buffer.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        self.assertEqual(uploaded.json()["row_count"], 2)
        dataset_id = uploaded.json()["id"]
        analysis = self.client.get(f"/api/analysis/datasets/{dataset_id}/analysis")
        self.assertEqual(analysis.status_code, 200, analysis.text)
        score = next(column for column in analysis.json()["columns"] if column["name"] == "score")
        self.assertEqual(score["numeric_statistics"]["mean"], 85)

    def test_validation_authentication_ownership_and_deletion(self):
        uploaded = self._upload("../../safe.csv")
        self.assertEqual(uploaded.json()["filename"], "safe.csv")
        dataset_id = uploaded.json()["id"]

        self.assertEqual(len(self.client.get("/api/analysis/datasets").json()), 1)
        app.dependency_overrides[get_current_user] = lambda: self.other_user
        self.assertEqual(self.client.get("/api/analysis/datasets").json(), [])
        self.assertEqual(
            self.client.get(f"/api/analysis/datasets/{dataset_id}").status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(f"/api/analysis/datasets/{dataset_id}").status_code,
            404,
        )
        app.dependency_overrides[get_current_user] = lambda: self.user

        with self.session_factory() as db:
            dataset = db.get(AnalysisDataset, dataset_id)
            stored_path = analysis_service.resolve_dataset_path(dataset)
        self.assertTrue(stored_path.is_file())
        deleted = self.client.delete(f"/api/analysis/datasets/{dataset_id}")
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(stored_path.exists())
        with self.session_factory() as db:
            self.assertIsNone(db.scalar(select(AnalysisDataset).where(AnalysisDataset.id == dataset_id)))

        app.dependency_overrides.pop(get_current_user)
        unauthenticated = self.client.get("/api/analysis/datasets")
        self.assertEqual(unauthenticated.status_code, 401)

    def test_upload_rejects_bad_file_empty_dataset_mime_and_size(self):
        self.assertEqual(self._upload("wrong.txt").status_code, 400)
        self.assertEqual(self._upload(data=b"").status_code, 400)
        self.assertEqual(
            self._upload(content_type="application/json").status_code,
            400,
        )
        self.assertEqual(
            self._upload(data=b"header\n").status_code,
            422,
        )
        self.assertEqual(
            self._upload("broken.xlsx", b"PK\x03\x04invalid", "application/zip").status_code,
            422,
        )
        with patch("app.api.analysis.MAX_DATASET_UPLOAD_BYTES", 10):
            oversized = self._upload(data=b"x" * 11)
        self.assertEqual(oversized.status_code, 413)

    def test_ai_answers_are_grounded_and_provider_errors_are_safe(self):
        dataset_id = self._upload().json()["id"]
        grounded = DatasetAIAnalysis(
            answer="The mean score is 22.5.",
            supporting_facts=['"mean": 22.5'],
        )
        with patch(
            "app.api.analysis.gemini_service.generate_structured_response",
            return_value=grounded,
        ) as generate:
            response = self.client.post(
                f"/api/analysis/datasets/{dataset_id}/questions",
                json={"question": "What is the average score?"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["answer"], grounded.answer)
        self.assertNotIn("not-a-number", generate.call_args.args[0])

        unsupported = DatasetAIAnalysis(
            answer="The mean score is 999.",
            supporting_facts=["unsupported fact"],
        )
        with patch(
            "app.api.analysis.gemini_service.generate_structured_response",
            return_value=unsupported,
        ):
            rejected = self.client.post(
                f"/api/analysis/datasets/{dataset_id}/questions",
                json={"question": "What is the average score?"},
            )
        self.assertEqual(rejected.status_code, 502)

        with patch(
            "app.api.analysis.gemini_service.generate_structured_response",
            side_effect=AIResponseError(
                "The AI service is temporarily unavailable.", 503
            ),
        ):
            unavailable = self.client.post(
                f"/api/analysis/datasets/{dataset_id}/questions",
                json={"question": "Summarize this dataset."},
            )
        self.assertEqual(unavailable.status_code, 503)


if __name__ == "__main__":
    unittest.main()
