# Every model must be imported here so Alembic can see all the tables.
from app.models.chat import ChatConversation, ChatMessage
from app.models.analysis_dataset import AnalysisDataset
from app.models.campus import (
    CampusAnnouncement,
    CampusDepartment,
    CampusEvent,
    CampusInfo,
)
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_graph import (
    KnowledgeGraph,
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
)
from app.models.profile import UserProfile
from app.models.progress import ProgressRecord
from app.models.user import User
from app.models.video_project import VideoProject

__all__ = [
    "User",
    "UserProfile",
    "ProgressRecord",
    "AnalysisDataset",
    "CampusInfo",
    "CampusDepartment",
    "CampusAnnouncement",
    "CampusEvent",
    "Document",
    "DocumentChunk",
    "KnowledgeGraph",
    "KnowledgeGraphNode",
    "KnowledgeGraphEdge",
    "ChatConversation",
    "ChatMessage",
    "VideoProject",
]