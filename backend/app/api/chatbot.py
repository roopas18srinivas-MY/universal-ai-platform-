"""Chatbot router: saves the logged-in user's conversations and messages.
AI replies are not generated yet (no LLM provider is configured)."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.chat import (
    ConversationCreate,
    ConversationRead,
    ConversationWithMessages,
    MessageCreate,
    MessageRead,
)
from app.services import chat_service
from app.services.gemini_service import AIResponseError

router = APIRouter(
    prefix="/api/chatbot",
    tags=["Chatbot"],
)


class UserMessageIn(BaseModel):
    """What a client may send. There is no role field: the server sets it."""

    model_config = ConfigDict(str_strip_whitespace=True)

    content: str = Field(min_length=1, max_length=8000)


@router.get("/test")
async def chatbot_test():
    """Simple test endpoint to confirm this router is working."""
    return {"router": "chatbot", "status": "working"}


def _not_found() -> HTTPException:
    # Same answer for "does not exist" and "belongs to someone else".
    return HTTPException(status_code=404, detail="Conversation not found.")


# Plain "def" routes: the database calls are blocking, so FastAPI runs them
# in a worker thread. Every route is scoped to the logged-in user.
@router.post(
    "/conversations", response_model=ConversationRead, status_code=status.HTTP_201_CREATED
)
def create_my_conversation(
    payload: ConversationCreate | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Creates a conversation. The body is optional."""
    return chat_service.create_conversation(
        db, current_user.id, payload or ConversationCreate()
    )


@router.get("/conversations", response_model=list[ConversationRead])
def list_my_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lists your conversations, most recently active first."""
    return chat_service.list_conversations(db, current_user.id)


@router.get("/conversations/{conversation_id}", response_model=ConversationWithMessages)
def read_my_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns one of your conversations with all its messages."""
    conversation = chat_service.get_conversation(db, current_user.id, conversation_id)
    if conversation is None:
        raise _not_found()
    return conversation


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageRead,
    status_code=status.HTTP_201_CREATED,
)
def add_my_message(
    conversation_id: int,
    payload: UserMessageIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Saves your message. AI replies will be added in a later step."""
    message = chat_service.add_message(
        db,
        current_user.id,
        conversation_id,
        MessageCreate(role="user", content=payload.content),
    )
    if message is None:
        raise _not_found()
    return message


class ChatExchange(BaseModel):
    """Result of one chat turn: the saved user message and the AI reply."""

    user_message: MessageRead
    assistant_message: MessageRead


@router.post(
    "/conversations/{conversation_id}/chat",
    response_model=ChatExchange,
    status_code=status.HTTP_201_CREATED,
)
def chat_with_ai(
    conversation_id: int,
    payload: UserMessageIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Saves your message, gets a Gemini reply, saves it, and returns both."""
    try:
        result = chat_service.send_message_and_reply(
            db, current_user.id, conversation_id, payload.content
        )
    except AIResponseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    if result is None:
        raise _not_found()
    user_message, assistant_message = result
    return ChatExchange(
        user_message=MessageRead.model_validate(user_message),
        assistant_message=MessageRead.model_validate(assistant_message),
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes one of your conversations and its messages."""
    if not chat_service.delete_conversation(db, current_user.id, conversation_id):
        raise _not_found()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
