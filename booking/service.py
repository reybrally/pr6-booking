from dataclasses import dataclass
from booking.domain import Booking

@dataclass(frozen=True)
class Created:
    booking: Booking
    notification_sent: bool


class BookingService:
    def __init__(self, repository, notifier, clock):
        raise NotImplementedError

    def create(self, room_id, user_id, start, end):
        raise NotImplementedError

    def get(self, booking_id):
        raise NotImplementedError

    def list(self, room_id):
        raise NotImplementedError

    def cancel(self, booking_id, user_id):
        raise NotImplementedError
