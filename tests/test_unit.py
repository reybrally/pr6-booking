"""Unit: бизнес-правила без HTTP, часов ОС, БД и уведомлений."""
import unittest
from datetime import datetime, timedelta
from booking.domain import ACTIVE, CANCELLED, Booking, BookingError, overlaps, validate_interval, validate_cancellation, validate_id


def t(hour, minute=0, second=0, day=16):
    return datetime(2030, 1, day, hour, minute, second)


class TestRules(unittest.TestCase):
    def assert_code(self, code, fn, *args):
        with self.assertRaises(BookingError) as caught:
            fn(*args)
        self.assertEqual(code, caught.exception.code)

    def test_U01_order(self):
        for start, end in [(t(10), t(10)), (t(11), t(10))]:
            with self.subTest(start=start, end=end):
                self.assert_code("INVALID_ORDER", validate_interval, start, end)
        validate_interval(t(10), t(11))

    def test_U02_working_hours(self):
        for start, end in [(t(8), t(8, 30)), (t(19, 30), t(20))]:
            validate_interval(start, end)
        for start, end in [(t(7, 59, 59), t(8, 30)), (t(19, 30), t(20, 0, 1)), (t(19), t(8, 30, day=17))]:
            with self.subTest(start=start, end=end):
                self.assert_code("OUTSIDE_WORKING_HOURS", validate_interval, start, end)

    def test_U03_duration(self):
        for seconds, allowed in [(1799, False), (1800, True), (1801, True), (7199, True), (7200, True), (7201, False)]:
            with self.subTest(seconds=seconds):
                end = t(10) + timedelta(seconds=seconds)
                if allowed:
                    validate_interval(t(10), end)
                else:
                    self.assert_code("INVALID_DURATION", validate_interval, t(10), end)

    def test_U04_overlap(self):
        for start, end, expected in [
            (t(9), t(10), False), (t(11), t(12), False),
            (t(9), t(9, 59), False), (t(11, 1), t(12), False),
            (t(9, 30), t(10, 30), True), (t(10, 30), t(11, 30), True),
            (t(10), t(11), True), (t(10, 10), t(10, 50), True),
            (t(9), t(12), True), (t(10, 59, 59), t(12), True),
        ]:
            with self.subTest(start=start, end=end):
                self.assertEqual(expected, overlaps(t(10), t(11), start, end))
                self.assertEqual(expected, overlaps(start, end, t(10), t(11)))

    def test_U05_cancel_owner_and_status(self):
        booking = Booking("b1", "r1", "u1", t(10), t(11))
        validate_cancellation(booking, "u1", t(9, 59, 59))
        self.assert_code("NOT_OWNER", validate_cancellation, booking, "u2", t(9))
        cancelled = Booking("b1", "r1", "u1", t(10), t(11), CANCELLED)
        self.assert_code("NOT_ACTIVE", validate_cancellation, cancelled, "u1", t(9))

    def test_U06_cancel_time_boundary(self):
        booking = Booking("b1", "r1", "u1", t(10), t(11), ACTIVE)
        for now in (t(10), t(10, 0, 1), t(11)):
            self.assert_code("ALREADY_STARTED", validate_cancellation, booking, "u1", now)
        validate_cancellation(booking, "u1", t(9, 59, 59))

    def test_U07_identifiers(self):
        for value in ("u1", "employee-42", "r_01"):
            self.assertEqual(value, validate_id(value))
        for value in ("", " ", " u1 ", None, 42):
            self.assert_code("INVALID_ID", validate_id, value)

    def test_U08_time_precision(self):
        self.assert_code("INVALID_TIME", validate_interval, t(10).replace(microsecond=1), t(11))
        validate_interval(t(10, 0, 1), t(11, 0, 1))
