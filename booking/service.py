from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, Callable
from uuid import uuid4

from booking.domain import Booking, validate_id, validate_interval
from booking.notifications import NotificationError


class Repository(Protocol):
    def create(self, booking: Booking) -> Booking: ...
    def get(self, booking_id: str) -> Booking: ...
    def list(self, room_id: str) -> list[Booking]: ...
    def cancel(self, booking_id: str, user_id: str, now: datetime) -> Booking: ...


class Notifier(Protocol):
    def send(self, booking: Booking) -> None: ...


@dataclass(frozen=True)
class Created:
    booking: Booking
    notification_sent: bool


class BookingService:
    def __init__(self, repository: Repository, notifier: Notifier, clock: Callable[[], datetime]):
        self.repository = repository
        self.notifier = notifier
        self.clock = clock

    def create(self, room_id, user_id, start, end):
        validate_id(room_id)
        validate_id(user_id)
        validate_interval(start, end)
        saved = self.repository.create(Booking(str(uuid4()), room_id, user_id, start, end))
        # The booking was committed before contacting the notification component.
        # A failed notification is not presented as a failed booking.
        try:
            self.notifier.send(saved)
        except NotificationError:
            return Created(saved, False)
        return Created(saved, True)

    def get(self, booking_id):
        return self.repository.get(validate_id(booking_id))

    def list(self, room_id):
        return self.repository.list(validate_id(room_id))

    def cancel(self, booking_id, user_id):
        validate_id(booking_id)
        validate_id(user_id)
        return self.repository.cancel(booking_id, user_id, self.clock())
