"""The application never sends real messages; this boundary accepts event data."""
import json
import logging
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler, Request

from booking.domain import Booking


class NotificationError(Exception):
    """The notification component did not accept the event."""


def notification_payload(booking: Booking) -> dict:
    return {
        "booking_id": booking.id,
        "room_id": booking.room_id,
        "user_id": booking.user_id,
        "start": booking.start.isoformat(timespec="seconds"),
        "end": booking.end.isoformat(timespec="seconds"),
    }


class LoggingNotifier:
    """Local stub; accepting the event only writes to console."""
    def send(self, booking):
        logging.info("Notification stub: %s", notification_payload(booking))


class HttpNotifier:
    """Optional adapter. URL specifies the full endpoint of a local test receiver."""
    def __init__(self, url, timeout=2):
        self.url = url
        self.timeout = timeout
        self.client = build_opener(ProxyHandler({}))

    def send(self, booking):
        request = Request(self.url, data=json.dumps(notification_payload(booking)).encode("utf-8"),
                          headers={"Content-Type": "application/json"}, method="POST")
        try:
            with self.client.open(request, timeout=self.timeout) as response:
                if not 200 <= response.status < 300:
                    raise NotificationError(f"Unexpected status {response.status}")
        except (URLError, OSError, ValueError) as exc:
            raise NotificationError("Notification Service unavailable") from exc
