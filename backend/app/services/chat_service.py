"""Chat database functions. Every function is scoped to one user."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.base import utc_now
from app.models.chat import ChatConversation, ChatMessage
from app.schemas.chat import ConversationCreate, MessageCreate
from app.services import gemini_service


def create_conversation(
    db: Session, user_id: int, payload: ConversationCreate
) -> ChatConversation:
    conversation = ChatConversation(user_id=user_id, title=payload.title)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def get_conversation(
    db: Session, user_id: int, conversation_id: int
) -> ChatConversation | None:
    return db.scalar(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user_id,
        )
    )


def list_conversations(db: Session, user_id: int) -> list[ChatConversation]:
    stmt = (
        select(ChatConversation)
        .where(ChatConversation.user_id == user_id)
        .order_by(ChatConversation.updated_at.desc())
    )
    return list(db.scalars(stmt))


def add_message(
    db: Session, user_id: int, conversation_id: int, payload: MessageCreate
) -> ChatMessage | None:
    conversation = get_conversation(db, user_id, conversation_id)
    if conversation is None:
        return None
    message = ChatMessage(
        conversation_id=conversation.id, role=payload.role, content=payload.content
    )
    db.add(message)
    conversation.updated_at = utc_now()
    db.commit()
    db.refresh(message)
    return message


def delete_conversation(db: Session, user_id: int, conversation_id: int) -> bool:
    conversation = get_conversation(db, user_id, conversation_id)
    if conversation is None:
        return False
    db.delete(conversation)
    db.commit()
    return True


def send_message_and_reply(
    db: Session, user_id: int, conversation_id: int, content: str
) -> tuple[ChatMessage, ChatMessage] | None:
    """Saves the user's message, asks Gemini, then saves the assistant's reply.

    Returns (user_message, assistant_message), or None if the conversation does
    not exist or belongs to someone else. If Gemini fails, gemini_service raises
    AIResponseError and the user's message stays saved (nothing is lost).
    """
    conversation = get_conversation(db, user_id, conversation_id)
    if conversation is None:
        return None

    # History BEFORE the new message, copied into plain tuples.
    history = [
        (m.role, m.content)
        for m in db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conversation.id,
                ChatMessage.role.in_(("user", "assistant")),
            )
            .order_by(ChatMessage.id)
        )
    ]

    user_message = add_message(
        db, user_id, conversation_id, MessageCreate(role="user", content=content)
    )
    if user_message is None:
        return None

    reply_text = gemini_service.generate_reply(history, content)

    assistant_message = add_message(
        db, user_id, conversation_id, MessageCreate(role="assistant", content=reply_text)
    )
    if assistant_message is None:
        return None
    return user_message, assistant_message
