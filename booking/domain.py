from dataclasses import dataclass
from datetime import datetime, time, timedelta

ACTIVE = "ACTIVE"
CANCELLED = "CANCELLED"
OPENING = time(8)
CLOSING = time(20)
MIN_DURATION = timedelta(minutes=30)
MAX_DURATION = timedelta(hours=2)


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
    if start.tzinfo is not None or end.tzinfo is not None:
        raise BookingError("INVALID_TIME", "Use local time without timezone offset")
    if start.microsecond or end.microsecond:
        raise BookingError("INVALID_TIME", "Time precision is one second")
    if start >= end:
        raise BookingError("INVALID_ORDER", "Start must precede end")
    if start.date() != end.date() or start.time() < OPENING or end.time() > CLOSING:
        raise BookingError("OUTSIDE_WORKING_HOURS", "Booking must fit within 08:00–20:00 of one day")
    if not MIN_DURATION <= end - start <= MAX_DURATION:
        raise BookingError("INVALID_DURATION", "Duration must be between 30 and 120 minutes")


def overlaps(start: datetime, end: datetime, other_start: datetime, other_end: datetime) -> bool:
    return start < other_end and other_start < end


def validate_cancellation(booking: Booking, user_id: str, now: datetime) -> None:
    if booking.user_id != user_id:
        raise BookingError("NOT_OWNER", "Only the owner can cancel", 403)
    if booking.status != ACTIVE:
        raise BookingError("NOT_ACTIVE", "Booking is not active", 409)
    if now >= booking.start:
        raise BookingError("ALREADY_STARTED", "Booking already started", 409)


def validate_id(value: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise BookingError("INVALID_ID", "Identifier must be a non-empty trimmed string")
    return value
