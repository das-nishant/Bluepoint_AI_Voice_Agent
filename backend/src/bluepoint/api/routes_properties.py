"""Property catalog lookup and registration endpoints (FR-03, FR-04)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from bluepoint.api.dependencies import require_api_key
from bluepoint.db.database import get_db
from bluepoint.schemas import PropertyCreate, PropertyRead
from bluepoint.services.property_service import PropertyService

router = APIRouter(prefix="/api/v1/properties", tags=["Properties"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[PropertyRead])
def list_properties(db: Session = Depends(get_db)) -> list[PropertyRead]:
    """Return all approved property records with runtime freshness evaluation."""
    return PropertyService(db).list_properties()


@router.post("", response_model=PropertyRead, status_code=status.HTTP_201_CREATED)
def upsert_property(payload: PropertyCreate, db: Session = Depends(get_db)) -> PropertyRead:
    """Create or update an approved property record."""
    return PropertyService(db).upsert_property(payload)


@router.get("/{property_id}", response_model=PropertyRead)
def get_property(property_id: str, db: Session = Depends(get_db)) -> PropertyRead:
    """Retrieve verified property facts strictly by property_id."""
    try:
        return PropertyService(db).get_property(property_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
