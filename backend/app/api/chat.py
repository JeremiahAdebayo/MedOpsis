from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.database import get_db
from app.models import User
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.conversations import (
    load_conversation_history,
    save_conversation_turn,
)
from app.services.gemini import (
    GeminiConfigurationError,
    GeminiServiceError,
    generate_medical_response,
)

router = APIRouter(tags=["medical chat"])


@router.post("/api/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    database: Session = Depends(get_db),
) -> ChatResponse:
    conversation_id = request.conversation_id or uuid4()
    history = load_conversation_history(database, current_user.id, conversation_id)

    try:
        assistant_response = generate_medical_response(
            request.message,
            request.language,
            history,
        )
    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The medical AI service is temporarily unavailable.",
        ) from exc

    save_conversation_turn(
        database=database,
        user_id=current_user.id,
        conversation_id=conversation_id,
        user_message=request.message,
        assistant_response=assistant_response,
        language=request.language,
    )

    return ChatResponse(conversation_id=conversation_id, response=assistant_response)
