"""AI M&A Research Assistant API (evidence-grounded, read-only)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.api.deals import _get_deal
from backend.app.database import get_db
from backend.app.models import User
from backend.app.security import get_current_user
from backend.app.services.ai_assistant import answer_research_question

router = APIRouter(prefix="/ai", tags=["ai"])


class AIQueryRequest(BaseModel):
    deal_id: str
    question: str = Field(min_length=2, max_length=2000)


@router.post("/query")
def query_assistant(
    payload: AIQueryRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Answer an M&A due-diligence question strictly from retrieved evidence."""
    deal = _get_deal(db, user, payload.deal_id)
    return answer_research_question(db, deal, payload.question)


@router.post("/memo-draft")
def draft_memo_section(
    payload: AIQueryRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Generate an evidence-cited investment-committee memo commentary draft."""
    deal = _get_deal(db, user, payload.deal_id)
    prompt = f"Draft an Investment Committee commentary section addressing: {payload.question}"
    return answer_research_question(db, deal, prompt)
