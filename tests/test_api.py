"""API: настоящий HTTP-сервер и JSON, сервисный слой заменён Mock."""
import unittest
from unittest.mock import Mock
from booking.domain import Booking, BookingError, CANCELLED
from booking.service import BookingService, Created
from tests.helpers import api_server, call, payload, time_at


class TestHttpAPI(unittest.TestCase):
    def setUp(self):
        self.service = Mock(spec=BookingService)
        self.booking = Booking("b1", "r1", "u1", time_at(10), time_at(11))
        self.server = api_server(self.service)
        self.url = self.server.__enter__()
        self.addCleanup(self.server.__exit__, None, None, None)

    def test_A01_create(self):
        self.service.create.return_value = Created(self.booking, True)
        status, data = call(self.url, "POST", "/bookings", payload())
        self.assertEqual(201, status)
        self.assertEqual({"id":"b1", **payload(), "status":"ACTIVE", "notification_status":"SENT"}, data)
        self.service.create.assert_called_once_with("r1", "u1", time_at(10), time_at(11))

    def test_A02_get(self):
        self.service.get.return_value = self.booking
        status, data = call(self.url, "GET", "/bookings/b1")
        self.assertEqual((200, {"id":"b1", **payload(), "status":"ACTIVE"}), (status, data))
        self.service.get.assert_called_once_with("b1")

    def test_A03_list(self):
        for result in ([], [self.booking]):
            with self.subTest(result=result):
                self.service.list.return_value = result
                status, data = call(self.url, "GET", "/rooms/r1/bookings")
                self.assertEqual(200, status)
                self.assertEqual([{"id":"b1", **payload(), "status":"ACTIVE"}] if result else [], data)
        self.service.list.assert_called_with("r1")

    def test_A04_cancel(self):
        self.service.cancel.return_value = Booking("b1", "r1", "u1", time_at(10), time_at(11), CANCELLED)
        status, data = call(self.url, "POST", "/bookings/b1/cancel", {"user_id":"u1"})
        self.assertEqual((200, "CANCELLED"), (status, data["status"]))
        self.service.cancel.assert_called_once_with("b1", "u1")

    def test_A05_invalid_input(self):
        cases = [
            ({**payload(), "start":"not-a-date"}, None),
            ({**payload(), "end":"2030-01-16T11:00:00+03:00"}, None),
            ({**payload(), "user_id":" "}, None),
            ({**payload(), "room_id":5}, None),
            ({"room_id":"r1"}, None),
            ({**payload(), "extra":True}, None),
            (None, b'{broken'), (None, b'[]'), (None, b''),
        ]
        for body, raw in cases:
            with self.subTest(body=body, raw=raw):
                status, data = call(self.url, "POST", "/bookings", body, raw)
                self.assertEqual(422, status)
                self.assertIn("code", data)
                self.assertIn("message", data)
        self.service.create.assert_not_called()

    def test_A06_domain_errors_are_http_errors(self):
        for code, expected in [("ROOM_NOT_FOUND",404),("CONFLICT",409),("INVALID_DURATION",422)]:
            self.service.create.side_effect = BookingError(code, "test error", expected)
            self.assertEqual((expected, {"code":code,"message":"test error"}), call(self.url,"POST","/bookings",payload()))

    def test_A07_cancel_errors(self):
        for code, expected in [("NOT_OWNER",403),("NOT_ACTIVE",409),("ALREADY_STARTED",409),("BOOKING_NOT_FOUND",404)]:
            self.service.cancel.side_effect = BookingError(code, "test error", expected)
            self.assertEqual((expected, {"code":code,"message":"test error"}), call(self.url,"POST","/bookings/b1/cancel",{"user_id":"u1"}))

    def test_A08_unknown_room_and_booking(self):
        self.service.get.side_effect = BookingError("BOOKING_NOT_FOUND", "no booking", 404)
        self.service.list.side_effect = BookingError("ROOM_NOT_FOUND", "no room", 404)
        self.assertEqual((404, "BOOKING_NOT_FOUND"), self.result_code(call(self.url,"GET","/bookings/no")))
        self.assertEqual((404, "ROOM_NOT_FOUND"), self.result_code(call(self.url,"GET","/rooms/no/bookings")))

    def test_A09_http_routing(self):
        self.assertEqual(404, call(self.url,"GET","/wrong")[0])
        self.assertEqual(405, call(self.url,"GET","/bookings")[0])
        self.assertEqual(405, call(self.url,"POST","/rooms/r1/bookings",{})[0])

    def test_A10_notification_failed_returns_saved_id(self):
        self.service.create.return_value = Created(self.booking, False)
        status, data = call(self.url, "POST", "/bookings", payload())
        self.assertEqual((201, "b1", "ACTIVE", "FAILED"), (status, data["id"], data["status"], data["notification_status"]))

    @staticmethod
    def result_code(response):
        return response[0], response[1]["code"]
