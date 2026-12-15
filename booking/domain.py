from dataclasses import dataclass
from datetime import datetime

ACTIVE = "ACTIVE"
CANCELLED = "CANCELLED"


class BookingError(Exception):
    def __init__(self, code: str, message: str, status: int = 422):
        self.code, self.message, self.status = code, message, status
        super().__init__(message)


@dataclass(frozen=True)
class Booking:
    id: str
    room_id: str
    user_id: str
    start: datetime
    end: datetime
    status: str = ACTIVE


def validate_interval(start: datetime, end: datetime) -> None:
    raise NotImplementedError


def overlaps(start: datetime, end: datetime, other_start: datetime, other_end: datetime) -> bool:
    raise NotImplementedError


def validate_cancellation(booking: Booking, user_id: str, now: datetime) -> None:
    raise NotImplementedError


def validate_id(value: str) -> str:
    raise NotImplementedError
