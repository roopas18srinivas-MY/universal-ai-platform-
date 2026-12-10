"""Input and output schemas for document knowledge graphs."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExtractedEntity(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=255)
    entity_type: str = Field(min_length=1, max_length=80)
    properties: dict[str, str] = Field(default_factory=dict)
    source_text: str = Field(min_length=1, max_length=2000)


class ExtractedRelationship(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source: str = Field(min_length=1, max_length=255)
    target: str = Field(min_length=1, max_length=255)
    relationship: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=500)
    source_text: str = Field(min_length=1, max_length=2000)


class KnowledgeGraphExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodes: list[ExtractedEntity] = Field(default_factory=list, max_length=200)
    edges: list[ExtractedRelationship] = Field(default_factory=list, max_length=500)


class GenerateKnowledgeGraphRequest(BaseModel):
    force: bool = False


class KnowledgeGraphNodeRead(BaseModel):
    id: int
    label: str
    type: str
    properties: dict[str, str]
    source_text: str


class KnowledgeGraphEdgeRead(BaseModel):
    id: int
    source: int
    target: int
    relationship: str
    description: str
    source_text: str


class KnowledgeGraphRead(BaseModel):
    id: int
    document_id: int
    generated_at: datetime
    nodes: list[KnowledgeGraphNodeRead]
    edges: list[KnowledgeGraphEdgeRead]
