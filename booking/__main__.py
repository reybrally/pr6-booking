import argparse
from datetime import datetime
import logging
from zoneinfo import ZoneInfo
from booking.api import make_server
from booking.notifications import HttpNotifier, LoggingNotifier
from booking.service import BookingService
from booking.storage import SQLiteRepository


def main():
    parser = argparse.ArgumentParser(description="Meeting room booking service")
    parser.add_argument("--db", default="booking.sqlite3")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--notification-url", help="Full URL of an optional test notification receiver")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    notifier = HttpNotifier(args.notification_url) if args.notification_url else LoggingNotifier()
    clock = lambda: datetime.now(ZoneInfo("Europe/Moscow")).replace(tzinfo=None)
    service = BookingService(SQLiteRepository(args.db), notifier, clock)
    with make_server(service, args.host, args.port) as server:
        print(f"Listening on http://{args.host}:{server.server_address[1]}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
