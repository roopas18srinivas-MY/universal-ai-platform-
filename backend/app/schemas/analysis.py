"""Request and response models for authenticated dataset analysis."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DatasetPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    file_type: str
    size_bytes: int
    row_count: int
    column_names: list[str]
    status: str
    created_at: datetime
    updated_at: datetime


class DatasetPreview(BaseModel):
    dataset_id: int
    filename: str
    columns: list[str]
    total_rows: int
    rows: list[dict[str, Any]]


class ValueFrequency(BaseModel):
    value: str
    count: int


class HistogramBucket(BaseModel):
    start: float
    end: float
    count: int


class NumericStatistics(BaseModel):
    count: int
    mean: float
    median: float
    mode: list[float]
    minimum: float
    maximum: float
    standard_deviation: float | None
    outlier_count: int


class ColumnAnalysis(BaseModel):
    name: str
    data_type: str
    missing_values: int
    unique_values: int
    invalid_values: int
    numeric_statistics: NumericStatistics | None
    distribution: list[ValueFrequency]
    histogram: list[HistogramBucket]


class Correlation(BaseModel):
    column_x: str
    column_y: str
    value: float | None


class DatasetAnalysis(BaseModel):
    dataset_id: int
    filename: str
    row_count: int
    column_count: int
    size_bytes: int
    duplicate_rows: int
    missing_values: int
    numerical_columns: list[str]
    categorical_columns: list[str]
    columns: list[ColumnAnalysis]
    correlations: list[Correlation]
    insights: list[str]


class DatasetInsights(BaseModel):
    dataset_id: int
    insights: list[str]


class DatasetCleaningInfo(BaseModel):
    dataset_id: int
    missing_values: int
    duplicate_rows: int
    columns_with_missing_values: list[str]
    columns_with_invalid_values: list[str]
    original_file_modified: bool = False


class ChartSeries(BaseModel):
    label: str
    data: list[Any]


class ChartData(BaseModel):
    dataset_id: int
    chart_type: str
    title: str
    x_label: str
    y_label: str
    labels: list[str]
    datasets: list[ChartSeries]
    matrix: list[list[float | None]] | None = None


class DatasetQuestion(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=1000)


class DatasetAnswer(BaseModel):
    dataset_id: int
    question: str
    answer: str
    supporting_facts: list[str]


class DatasetAIAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    answer: str = Field(min_length=1, max_length=3000)
    supporting_facts: list[str] = Field(default_factory=list, max_length=10)
