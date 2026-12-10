"""Dataset storage, parsing, exploratory analysis, and chart preparation."""

import csv
import io
import json
import math
import posixpath
import statistics
import zipfile
import zlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.base import utc_now
from app.models.analysis_dataset import AnalysisDataset
from app.schemas.analysis import ChartData, ChartSeries

MAX_DATASET_ROWS = 50_000
MAX_DATASET_COLUMNS = 50
MAX_OFFICE_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_PREVIEW_ROWS = 100
MAX_CHART_POINTS = 500
_MISSING_VALUES = {"", "na", "n/a", "null", "none", "nan"}

_X_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"


class DatasetProcessingError(Exception):
    """Invalid or unsupported dataset content with a safe client-facing message."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class ParsedDataset:
    columns: list[str]
    rows: list[list[str | None]]
    sheet_name: str | None = None


def _clean_cell(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return None if text.casefold() in _MISSING_VALUES else text


def _unique_headers(values: list[str | None]) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for index, value in enumerate(values, start=1):
        base = value or f"Column {index}"
        candidate = base
        suffix = 2
        while candidate.casefold() in seen:
            candidate = f"{base} ({suffix})"
            suffix += 1
        names.append(candidate)
        seen.add(candidate.casefold())
    if len(names) > MAX_DATASET_COLUMNS:
        raise DatasetProcessingError(
            f"Datasets may have at most {MAX_DATASET_COLUMNS} columns."
        )
    return names


def _append_record(
    columns: list[str],
    rows: list[list[str | None]],
    record: list[str | None],
) -> None:
    if len(record) > len(columns):
        extra_values = record[len(columns) :]
        if any(value is not None for value in extra_values):
            raise DatasetProcessingError(
                "A data row contains more values than the header."
            )
    normalized = (record[: len(columns)] + [None] * len(columns))[: len(columns)]
    if not any(value is not None for value in normalized):
        return
    rows.append(normalized)
    if len(rows) > MAX_DATASET_ROWS:
        raise DatasetProcessingError(
            f"Datasets may have at most {MAX_DATASET_ROWS} data rows."
        )


def _parse_csv(path: Path) -> ParsedDataset:
    raw = path.read_bytes()
    if b"\x00" in raw:
        raise DatasetProcessingError("The CSV file contains binary data.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")

    try:
        records = csv.reader(io.StringIO(text))
        headers: list[str] | None = None
        columns: list[str] = []
        rows: list[list[str | None]] = []
        for record in records:
            values = [_clean_cell(value) for value in record]
            if headers is None:
                if not any(value is not None for value in values):
                    continue
                headers = [value or None for value in values]
                columns = _unique_headers(headers)
                continue
            _append_record(columns, rows, values)
    except csv.Error as exc:
        raise DatasetProcessingError("The CSV dataset could not be read.") from exc

    if headers is None:
        raise DatasetProcessingError("The CSV dataset is empty or has no header row.")
    if not rows:
        raise DatasetProcessingError("The dataset must contain at least one data row.")
    return ParsedDataset(columns=columns, rows=rows)


def _column_index(reference: str) -> int:
    letters = "".join(character for character in reference if character.isalpha())
    if not letters:
        raise ValueError("Invalid spreadsheet cell reference.")
    column = 0
    for character in letters.upper():
        column = column * 26 + ord(character) - ord("A") + 1
    return column - 1


def _parse_xlsx(path: Path) -> ParsedDataset:
    try:
        with zipfile.ZipFile(path) as archive:
            if (
                sum(item.file_size for item in archive.infolist())
                > MAX_OFFICE_UNCOMPRESSED_BYTES
            ):
                raise DatasetProcessingError(
                    "The Excel workbook is too large to process."
                )
            names = set(archive.namelist())
            workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
            relationships = ElementTree.fromstring(
                archive.read("xl/_rels/workbook.xml.rels")
            )
            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in names:
                shared_root = ElementTree.fromstring(
                    archive.read("xl/sharedStrings.xml")
                )
                shared_strings = [
                    "".join(node.text or "" for node in item.iter(f"{_X_NS}t"))
                    for item in shared_root.findall(f"{_X_NS}si")
                ]

            targets = {
                relation.attrib["Id"]: relation.attrib["Target"]
                for relation in relationships.findall(
                    f"{_PKG_REL_NS}Relationship"
                )
            }
            sheets = workbook.findall(f"{_X_NS}sheets/{_X_NS}sheet")
            if not sheets:
                raise DatasetProcessingError(
                    "The Excel workbook does not contain a worksheet."
                )
            sheet_name = sheets[0].attrib.get("name", "Sheet1")
            relation_id = sheets[0].attrib.get(f"{_R_NS}id")
            target = targets.get(relation_id or "")
            if target is None:
                raise ValueError("The worksheet reference is missing.")
            target = target.replace("\\", "/")
            member = (
                target.lstrip("/")
                if target.startswith("/")
                else posixpath.normpath(posixpath.join("xl", target))
            )
            if not member.startswith("xl/") or ".." in member.split("/"):
                raise ValueError("Invalid worksheet path.")
            sheet_root = ElementTree.fromstring(archive.read(member))

            headers: list[str] | None = None
            columns: list[str] = []
            rows: list[list[str | None]] = []
            for row in sheet_root.iter(f"{_X_NS}row"):
                record: list[str | None] = []
                next_column = 0
                for cell in row.findall(f"{_X_NS}c"):
                    reference = cell.attrib.get("r")
                    column = _column_index(reference) if reference else next_column
                    if column >= MAX_DATASET_COLUMNS:
                        raise DatasetProcessingError(
                            f"Datasets may have at most {MAX_DATASET_COLUMNS} columns."
                        )
                    while len(record) <= column:
                        record.append(None)
                    cell_type = cell.attrib.get("t")
                    value_node = cell.find(f"{_X_NS}v")
                    if cell_type == "inlineStr":
                        value = "".join(
                            node.text or "" for node in cell.iter(f"{_X_NS}t")
                        )
                    elif value_node is None:
                        value = None
                    elif cell_type == "s":
                        value = shared_strings[int(value_node.text or "")]
                    elif cell_type == "b":
                        value = "TRUE" if value_node.text == "1" else "FALSE"
                    else:
                        value = value_node.text
                    record[column] = _clean_cell(value)
                    next_column = column + 1

                if not any(value is not None for value in record):
                    continue
                if headers is None:
                    headers = [value or None for value in record]
                    columns = _unique_headers(headers)
                else:
                    _append_record(columns, rows, record)

    except DatasetProcessingError:
        raise
    except (
        zipfile.BadZipFile,
        KeyError,
        IndexError,
        EOFError,
        NotImplementedError,
        RuntimeError,
        ValueError,
        ElementTree.ParseError,
        zlib.error,
    ) as exc:
        raise DatasetProcessingError(
            "The Excel workbook is invalid or cannot be read."
        ) from exc

    if headers is None:
        raise DatasetProcessingError("The Excel workbook has no header row.")
    if not rows:
        raise DatasetProcessingError("The dataset must contain at least one data row.")
    return ParsedDataset(columns=columns, rows=rows, sheet_name=sheet_name)


def parse_dataset(path: Path, file_type: str) -> ParsedDataset:
    if file_type == "csv":
        return _parse_csv(path)
    if file_type == "xlsx":
        return _parse_xlsx(path)
    raise DatasetProcessingError("Only CSV and XLSX datasets are supported.", 415)


def _to_number(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _quartile_outliers(values: list[float]) -> int:
    if len(values) < 4:
        return 0
    q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
    spread = q3 - q1
    lower = q1 - 1.5 * spread
    upper = q3 + 1.5 * spread
    return sum(value < lower or value > upper for value in values)


def _histogram(values: list[float], bucket_count: int = 10) -> list[dict[str, Any]]:
    if not values:
        return []
    minimum = min(values)
    maximum = max(values)
    if minimum == maximum:
        return [{"start": minimum, "end": maximum, "count": len(values)}]
    width = (maximum - minimum) / bucket_count
    buckets = [0] * bucket_count
    for value in values:
        index = min(int((value - minimum) / width), bucket_count - 1)
        buckets[index] += 1
    return [
        {
            "start": minimum + index * width,
            "end": maximum if index == bucket_count - 1 else minimum + (index + 1) * width,
            "count": count,
        }
        for index, count in enumerate(buckets)
    ]


def _numeric_statistics(values: list[float]) -> dict[str, Any]:
    frequencies = Counter(values)
    highest_frequency = max(frequencies.values())
    modes = (
        sorted(
            value
            for value, count in frequencies.items()
            if count == highest_frequency
        )[:10]
        if highest_frequency > 1
        else []
    )
    return {
        "count": len(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "mode": modes,
        "minimum": min(values),
        "maximum": max(values),
        "standard_deviation": statistics.stdev(values) if len(values) > 1 else None,
        "outlier_count": _quartile_outliers(values),
    }


def _correlation(left: list[float | None], right: list[float | None]) -> float | None:
    pairs = [
        (x, y)
        for x, y in zip(left, right)
        if x is not None and y is not None
    ]
    if len(pairs) < 3:
        return None
    xs = [pair[0] for pair in pairs]
    ys = [pair[1] for pair in pairs]
    mean_x = statistics.mean(xs)
    mean_y = statistics.mean(ys)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in pairs)
    denominator = math.sqrt(
        sum((x - mean_x) ** 2 for x in xs)
        * sum((y - mean_y) ** 2 for y in ys)
    )
    if denominator == 0:
        return None
    return numerator / denominator


def analyze_dataset(parsed: ParsedDataset) -> dict[str, Any]:
    columns_report: list[dict[str, Any]] = []
    numeric_columns: list[str] = []
    categorical_columns: list[str] = []
    numeric_values: dict[str, list[float | None]] = {}
    missing_total = 0

    for column_index, name in enumerate(parsed.columns):
        values = [row[column_index] for row in parsed.rows]
        present = [value for value in values if value is not None]
        missing = len(values) - len(present)
        missing_total += missing
        parsed_numbers = [_to_number(value) for value in values]
        valid_numbers = [value for value in parsed_numbers if value is not None]
        numeric_ratio = len(valid_numbers) / len(present) if present else 0
        is_numeric = bool(valid_numbers) and numeric_ratio >= 0.8
        invalid_values = (
            len(present) - len(valid_numbers)
            if is_numeric
            else sum(
                value is not None and value.startswith("#") and value.endswith("!")
                for value in values
            )
        )

        if is_numeric:
            numeric_columns.append(name)
            numeric_values[name] = parsed_numbers
            stats = _numeric_statistics(valid_numbers)
            unique_count = len(set(valid_numbers)) + len(
                {
                    value
                    for value in present
                    if _to_number(value) is None
                }
            )
            distribution: list[dict[str, Any]] = []
            histogram = _histogram(valid_numbers)
            data_type = "numerical"
        else:
            categorical_columns.append(name)
            frequencies = Counter(present)
            unique_count = len(frequencies)
            stats = None
            distribution = [
                {"value": value, "count": count}
                for value, count in frequencies.most_common(20)
            ]
            histogram = []
            data_type = "categorical"

        columns_report.append(
            {
                "name": name,
                "data_type": data_type,
                "missing_values": missing,
                "unique_values": unique_count,
                "invalid_values": invalid_values,
                "numeric_statistics": stats,
                "distribution": distribution,
                "histogram": histogram,
            }
        )

    seen_rows: set[tuple[str | None, ...]] = set()
    duplicate_rows = 0
    for row in parsed.rows:
        key = tuple(row)
        if key in seen_rows:
            duplicate_rows += 1
        else:
            seen_rows.add(key)

    correlations: list[dict[str, Any]] = []
    correlation_columns = numeric_columns[:20]
    for left_index, left_name in enumerate(correlation_columns):
        for right_name in correlation_columns[left_index + 1 :]:
            correlations.append(
                {
                    "column_x": left_name,
                    "column_y": right_name,
                    "value": _correlation(
                        numeric_values[left_name], numeric_values[right_name]
                    ),
                }
            )

    insights = [
        f"The dataset contains {len(parsed.rows)} rows and {len(parsed.columns)} columns."
    ]
    if missing_total:
        insights.append(f"{missing_total} cells are missing.")
    else:
        insights.append("No missing cell values were found.")
    if duplicate_rows:
        insights.append(f"{duplicate_rows} duplicate rows were found.")
    if numeric_columns:
        highest_mean = max(
            (
                (
                    column["name"],
                    column["numeric_statistics"]["mean"],
                )
                for column in columns_report
                if column["numeric_statistics"] is not None
            ),
            key=lambda item: item[1],
        )
        insights.append(
            f"{highest_mean[0]} has the highest numeric-column mean "
            f"({highest_mean[1]:.3g})."
        )
    for column in columns_report:
        stats = column["numeric_statistics"]
        if stats and stats["outlier_count"]:
            insights.append(
                f"{column['name']} has {stats['outlier_count']} potential "
                "outlier values using the 1.5×IQR rule."
            )
    strong_correlations = [
        item
        for item in correlations
        if item["value"] is not None and abs(item["value"]) >= 0.7
    ]
    for item in strong_correlations[:5]:
        direction = "positive" if item["value"] > 0 else "negative"
        insights.append(
            f"{item['column_x']} and {item['column_y']} have a strong "
            f"{direction} correlation (r={item['value']:.2f})."
        )
    for column in columns_report:
        if column["data_type"] == "categorical" and column["distribution"]:
            top = column["distribution"][0]
            insights.append(
                f"The most frequent value in {column['name']} is "
                f"{top['value']} ({top['count']} rows)."
            )
            break

    return {
        "row_count": len(parsed.rows),
        "column_count": len(parsed.columns),
        "duplicate_rows": duplicate_rows,
        "missing_values": missing_total,
        "numerical_columns": numeric_columns,
        "categorical_columns": categorical_columns,
        "columns": columns_report,
        "correlations": correlations,
        "insights": insights,
    }


def create_dataset_record(
    db: Session,
    user_id: int,
    filename: str,
    stored_path: str,
    file_type: str,
    size_bytes: int,
    parsed: ParsedDataset,
    report: dict[str, Any],
) -> AnalysisDataset:
    dataset = AnalysisDataset(
        user_id=user_id,
        filename=filename,
        stored_path=stored_path,
        file_type=file_type,
        size_bytes=size_bytes,
        row_count=len(parsed.rows),
        column_names=parsed.columns,
        analysis_metadata=report,
        status="ready",
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return dataset


def get_dataset(db: Session, user_id: int, dataset_id: int) -> AnalysisDataset | None:
    return db.scalar(
        select(AnalysisDataset).where(
            AnalysisDataset.id == dataset_id,
            AnalysisDataset.user_id == user_id,
        )
    )


def list_datasets(db: Session, user_id: int) -> list[AnalysisDataset]:
    return list(
        db.scalars(
            select(AnalysisDataset)
            .where(AnalysisDataset.user_id == user_id)
            .order_by(AnalysisDataset.created_at.desc())
        )
    )


def resolve_dataset_path(dataset: AnalysisDataset) -> Path | None:
    base = settings.upload_dir.resolve()
    candidate = (base / dataset.stored_path).resolve()
    if candidate == base or base not in candidate.parents:
        return None
    return candidate


def delete_dataset(db: Session, dataset: AnalysisDataset) -> None:
    db.delete(dataset)
    db.commit()


def dataset_preview(
    dataset: AnalysisDataset, parsed: ParsedDataset, limit: int
) -> dict[str, Any]:
    preview_rows = []
    numeric_columns = set(dataset.analysis_metadata["numerical_columns"])
    for row in parsed.rows[:limit]:
        preview = dict(zip(parsed.columns, row))
        for column in numeric_columns:
            value = preview[column]
            number = _to_number(value)
            if number is not None:
                preview[column] = int(number) if number.is_integer() else number
        preview_rows.append(preview)
    return {
        "dataset_id": dataset.id,
        "filename": dataset.filename,
        "columns": parsed.columns,
        "total_rows": len(parsed.rows),
        "rows": preview_rows,
    }


def cleaning_information(dataset: AnalysisDataset) -> dict[str, Any]:
    report = dataset.analysis_metadata
    return {
        "dataset_id": dataset.id,
        "missing_values": report["missing_values"],
        "duplicate_rows": report["duplicate_rows"],
        "columns_with_missing_values": [
            column["name"]
            for column in report["columns"]
            if column["missing_values"]
        ],
        "columns_with_invalid_values": [
            column["name"]
            for column in report["columns"]
            if column["invalid_values"]
        ],
        "original_file_modified": False,
    }


def _require_column(parsed: ParsedDataset, name: str | None) -> str:
    if name is None or name not in parsed.columns:
        raise DatasetProcessingError("Choose a valid dataset column.")
    return name


def create_chart(
    dataset: AnalysisDataset,
    parsed: ParsedDataset,
    chart_type: str,
    column: str | None = None,
    second_column: str | None = None,
) -> ChartData:
    report = dataset.analysis_metadata
    column_reports = {item["name"]: item for item in report["columns"]}

    if chart_type == "heatmap":
        numeric_columns = report["numerical_columns"][:20]
        if len(numeric_columns) < 2:
            raise DatasetProcessingError(
                "A correlation heatmap requires at least two numerical columns."
            )
        correlations = {
            frozenset((item["column_x"], item["column_y"])): item["value"]
            for item in report["correlations"]
        }
        matrix = []
        for left in numeric_columns:
            row = []
            for right in numeric_columns:
                if left == right:
                    row.append(1.0)
                else:
                    row.append(correlations.get(frozenset((left, right))))
            matrix.append(row)
        return ChartData(
            dataset_id=dataset.id,
            chart_type=chart_type,
            title="Numerical column correlation heatmap",
            x_label="Numerical columns",
            y_label="Numerical columns",
            labels=numeric_columns,
            datasets=[],
            matrix=matrix,
        )

    selected = _require_column(parsed, column)
    column_report = column_reports[selected]
    selected_index = parsed.columns.index(selected)
    values = [row[selected_index] for row in parsed.rows]

    if chart_type == "scatter":
        second = _require_column(parsed, second_column)
        if (
            selected not in report["numerical_columns"]
            or second not in report["numerical_columns"]
        ):
            raise DatasetProcessingError("Scatter plots require numerical columns.")
        second_index = parsed.columns.index(second)
        points = []
        for row in parsed.rows:
            x = _to_number(row[selected_index])
            y = _to_number(row[second_index])
            if x is not None and y is not None:
                points.append({"x": x, "y": y})
            if len(points) >= MAX_CHART_POINTS:
                break
        if not points:
            raise DatasetProcessingError("There are no valid pairs to chart.")
        return ChartData(
            dataset_id=dataset.id,
            chart_type=chart_type,
            title=f"{second} vs {selected}",
            x_label=selected,
            y_label=second,
            labels=[],
            datasets=[ChartSeries(label=f"{second} vs {selected}", data=points)],
        )

    if chart_type == "pie":
        if selected in report["numerical_columns"]:
            raise DatasetProcessingError("Pie charts require a categorical column.")
        counts = Counter(value for value in values if value is not None)
        frequent = counts.most_common(8)
        remainder = sum(count for _, count in counts.most_common()[8:])
        if remainder:
            frequent.append(("Other", remainder))
        if not frequent:
            raise DatasetProcessingError("There are no values to chart.")
        return ChartData(
            dataset_id=dataset.id,
            chart_type=chart_type,
            title=f"Distribution of {selected}",
            x_label=selected,
            y_label="Rows",
            labels=[value for value, _ in frequent],
            datasets=[
                ChartSeries(
                    label=selected,
                    data=[count for _, count in frequent],
                )
            ],
        )

    if selected in report["numerical_columns"]:
        numeric_values = [_to_number(value) for value in values]
        if chart_type == "histogram":
            buckets = column_report["histogram"]
            labels = [
                f"{item['start']:.4g}-{item['end']:.4g}" for item in buckets
            ]
            data = [item["count"] for item in buckets]
            title = f"Histogram of {selected}"
            x_label = selected
            y_label = "Rows"
        elif chart_type in ("bar", "line"):
            indexed = [
                (index, value)
                for index, value in enumerate(numeric_values, start=1)
                if value is not None
            ][:MAX_CHART_POINTS]
            labels = [f"Row {index}" for index, _ in indexed]
            data = [value for _, value in indexed]
            title = f"{selected} by row"
            x_label = "Row"
            y_label = selected
        else:
            raise DatasetProcessingError("Unsupported chart type.")
    else:
        if chart_type != "bar":
            raise DatasetProcessingError(
                "This chart type requires a numerical column."
            )
        frequent = Counter(value for value in values if value is not None).most_common(
            20
        )
        if not frequent:
            raise DatasetProcessingError("There are no values to chart.")
        labels = [value for value, _ in frequent]
        data = [count for _, count in frequent]
        title = f"Most frequent values in {selected}"
        x_label = selected
        y_label = "Rows"

    return ChartData(
        dataset_id=dataset.id,
        chart_type=chart_type,
        title=title,
        x_label=x_label,
        y_label=y_label,
        labels=labels,
        datasets=[ChartSeries(label=selected, data=data)],
    )


def analysis_context(dataset: AnalysisDataset) -> str:
    """Limits AI context to computed summaries, never sending the raw data file."""
    report = dataset.analysis_metadata
    context = {
        "filename": dataset.filename,
        "row_count": report["row_count"],
        "column_count": report["column_count"],
        "missing_values": report["missing_values"],
        "duplicate_rows": report["duplicate_rows"],
        "columns": report["columns"],
        "correlations": report["correlations"],
        "insights": report["insights"],
    }
    return json.dumps(context, ensure_ascii=False)
