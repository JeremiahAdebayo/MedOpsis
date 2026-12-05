from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChatMessage

MAX_HISTORY_MESSAGES = 20


def load_conversation_history(
    database: Session,
    user_id: int,
    conversation_id: UUID,
) -> list[dict[str, str]]:
    messages = database.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.user_id == user_id,
            ChatMessage.conversation_id == str(conversation_id),
        )
        .order_by(ChatMessage.id.desc())
        .limit(MAX_HISTORY_MESSAGES)
    ).all()
    return [
        {"role": message.role, "content": message.content}
        for message in reversed(messages)
    ]


def save_conversation_turn(
    database: Session,
    user_id: int,
    conversation_id: UUID,
    user_message: str,
    assistant_response: str,
    language: str,
) -> None:
    database.add_all(
        [
            ChatMessage(
                user_id=user_id,
                conversation_id=str(conversation_id),
                role="user",
                content=user_message,
                language=language,
            ),
            ChatMessage(
                user_id=user_id,
                conversation_id=str(conversation_id),
                role="assistant",
                content=assistant_response,
                language=language,
            ),
        ]
    )
    database.commit()
