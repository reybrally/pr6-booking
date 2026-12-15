"""Contract: настоящий HTTP-адаптер уведомлений и сервер-заглушка получателя."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import tempfile
import unittest
from pathlib import Path
from booking.domain import BookingError
from booking.notifications import HttpNotifier
from booking.storage import SQLiteRepository
from booking.service import BookingService
from tests.helpers import run_server, time_at


class TestNotificationContract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = SQLiteRepository(Path(self.tmp.name) / "booking.sqlite3")
        self.requests = []
        self.status = 204
        owner = self
        class Receiver(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                content = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                persisted = owner.repo.get(content.get("booking_id", ""))
                owner.requests.append((self.path, self.headers["Content-Type"], content, persisted))
                self.send_response(owner.status)
                self.end_headers()
        self.server = run_server(ThreadingHTTPServer(("127.0.0.1",0),Receiver))
        self.url = self.server.__enter__()
        self.addCleanup(self.server.__exit__, None, None, None)
        self.service = BookingService(self.repo, HttpNotifier(self.url + "/notifications"), lambda: time_at(9))

    def create(self, room="r1", user="u1", start=None, end=None):
        return self.service.create(room,user,start or time_at(10),end or time_at(11))

    def test_C01_payload_and_saved_before_notify(self):
        result = self.create()
        self.assertTrue(result.notification_sent)
        self.assertEqual(1, len(self.requests))
        path, content_type, data, persisted = self.requests[0]
        self.assertEqual("/notifications", path)
        self.assertEqual("application/json", content_type)
        self.assertEqual({"booking_id":result.booking.id, "room_id":"r1", "user_id":"u1", "start":"2030-01-16T10:00:00", "end":"2030-01-16T11:00:00"}, data)
        self.assertEqual(result.booking, persisted)

    def test_C02_two_users_and_rooms(self):
        first = self.create()
        second = self.create("r2", "u2")
        self.assertNotEqual(first.booking.id, second.booking.id)
        self.assertEqual([(first.booking.id,"u1","r1"),(second.booking.id,"u2","r2")], [(x[2]["booking_id"],x[2]["user_id"],x[2]["room_id"]) for x in self.requests])

    def test_C03_seconds_are_preserved(self):
        self.create(start=time_at(10,15,30),end=time_at(11,45,45))
        data = self.requests[0][2]
        self.assertEqual(("2030-01-16T10:15:30","2030-01-16T11:45:45"), (data["start"], data["end"]))

    def test_C04_no_notification_for_refused_create_or_cancel(self):
        first = self.create()
        with self.assertRaises(BookingError):
            self.create()
        with self.assertRaises(BookingError):
            self.create(start=time_at(7,59),end=time_at(8,30))
        self.service.cancel(first.booking.id, "u1")
        self.assertEqual(1, len(self.requests))

    def test_C05_upstream_failure_retains_booking(self):
        self.status = 503
        result = self.create()
        self.assertFalse(result.notification_sent)
        self.assertEqual(result.booking, self.service.get(result.booking.id))
        self.assertEqual("ACTIVE", result.booking.status)
        self.assertEqual(1, len(self.requests))
