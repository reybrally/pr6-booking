from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import re
from urllib.parse import unquote, urlsplit

from booking.domain import BookingError, validate_id

LOCAL_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?")


def parse_time(value):
    if not isinstance(value, str) or not LOCAL_TIME.fullmatch(value):
        raise BookingError("INVALID_TIME", "Use YYYY-MM-DDTHH:MM[:SS] without timezone offset")
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise BookingError("INVALID_TIME", "Invalid calendar date or time") from exc


def booking_json(booking):
    return {
        "id": booking.id, "room_id": booking.room_id, "user_id": booking.user_id,
        "start": booking.start.isoformat(timespec="seconds"),
        "end": booking.end.isoformat(timespec="seconds"), "status": booking.status,
    }


def make_server(service, host="127.0.0.1", port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            logging.debug(fmt, *args)

        def reply(self, status, payload):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def read_body(self, required):
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 16_384:
                    raise ValueError
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict) or set(data) != required:
                    raise ValueError
                return data
            except (ValueError, UnicodeError) as exc:
                raise BookingError("INVALID_BODY", "JSON body must contain exactly the required fields") from exc

        def dispatch(self, method):
            parts = [unquote(x) for x in urlsplit(self.path).path.strip("/").split("/")]
            try:
                if parts == ["bookings"]:
                    if method != "POST":
                        raise BookingError("METHOD_NOT_ALLOWED", "Use POST", 405)
                    body = self.read_body({"room_id", "user_id", "start", "end"})
                    result = service.create(validate_id(body["room_id"]), validate_id(body["user_id"]),
                                            parse_time(body["start"]), parse_time(body["end"]))
                    data = booking_json(result.booking)
                    data["notification_status"] = "SENT" if result.notification_sent else "FAILED"
                    self.reply(201, data)
                elif len(parts) == 2 and parts[0] == "bookings":
                    if method != "GET":
                        raise BookingError("METHOD_NOT_ALLOWED", "Use GET", 405)
                    self.reply(200, booking_json(service.get(parts[1])))
                elif len(parts) == 3 and parts[0] == "rooms" and parts[2] == "bookings":
                    if method != "GET":
                        raise BookingError("METHOD_NOT_ALLOWED", "Use GET", 405)
                    self.reply(200, [booking_json(b) for b in service.list(parts[1])])
                elif len(parts) == 3 and parts[0] == "bookings" and parts[2] == "cancel":
                    if method != "POST":
                        raise BookingError("METHOD_NOT_ALLOWED", "Use POST", 405)
                    body = self.read_body({"user_id"})
                    self.reply(200, booking_json(service.cancel(parts[1], validate_id(body["user_id"]))))
                else:
                    raise BookingError("ROUTE_NOT_FOUND", "Unknown route", 404)
            except BookingError as exc:
                self.reply(exc.status, {"code": exc.code, "message": exc.message})
            except Exception:
                logging.exception("Request processing failed")
                self.reply(500, {"code": "INTERNAL_ERROR", "message": "Internal service error"})

        def do_GET(self):
            self.dispatch("GET")

        def do_POST(self):
            self.dispatch("POST")

        def do_PUT(self):
            self.dispatch("PUT")

        def do_DELETE(self):
            self.dispatch("DELETE")

    return ThreadingHTTPServer((host, port), Handler)
