"""FastAPI dependencies. Tests override these to inject fakes."""
from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.ml.predictor import RULPredictor, get_predictor
from app.services.commands import CommandPublisher, get_command_publisher


def predictor_dep() -> RULPredictor:
    return get_predictor()


def publisher_dep() -> CommandPublisher:
    return get_command_publisher()


class Pagination:
    def __init__(
        self,
        limit: int = Query(50, ge=1, le=500, description="Maximum items to return"),
        offset: int = Query(0, ge=0, description="Items to skip"),
    ) -> None:
        self.limit, self.offset = limit, offset


DB = Annotated[Session, Depends(get_db)]
Predictor = Annotated[RULPredictor, Depends(predictor_dep)]
Publisher = Annotated[CommandPublisher, Depends(publisher_dep)]
Paging = Annotated[Pagination, Depends()]
