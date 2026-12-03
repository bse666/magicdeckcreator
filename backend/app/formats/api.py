"""HTTP API for formats and their rules."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.formats.rules import FormatDetails, format_details, get_rules, load_catalog

router = APIRouter(prefix="/api/formats", tags=["formats"])

Session = Annotated[AsyncSession, Depends(get_session)]


class FormatList(BaseModel):
    rules_updated: str
    banned_list_url: str
    tournament_rules_url: str
    formats: list[FormatDetails]


@router.get("")
async def list_formats(session: Session) -> FormatList:
    catalog = load_catalog()
    return FormatList(
        rules_updated=catalog.rules_updated,
        banned_list_url=catalog.banned_list_url,
        tournament_rules_url=catalog.tournament_rules_url,
        formats=[await format_details(session, rules) for rules in catalog.formats],
    )


@router.get("/{format_id}")
async def get_format(format_id: str, session: Session) -> FormatDetails:
    rules = get_rules(format_id)
    if rules is None:
        raise HTTPException(status_code=404, detail="Unknown format")
    return await format_details(session, rules)
