"""SQLite is responsible for atomic conflict checking and status updates."""
from contextlib import contextmanager
from datetime import datetime
import sqlite3

from booking.domain import ACTIVE, CANCELLED, Booking, BookingError, validate_cancellation


class SQLiteRepository:
    def __init__(self, path, rooms=("r1", "r2")):
        self.path = str(path)
        with self._connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS rooms (
                    id TEXT PRIMARY KEY
                );
                CREATE TABLE IF NOT EXISTS bookings (
                    id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL REFERENCES rooms(id),
                    user_id TEXT NOT NULL,
                    start TEXT NOT NULL,
                    end TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'CANCELLED')),
                    CHECK (start < end)
                );
                CREATE INDEX IF NOT EXISTS bookings_room_time
                    ON bookings(room_id, status, start, end);
            """)
            db.executemany("INSERT OR IGNORE INTO rooms(id) VALUES (?)", ((r,) for r in rooms))

    @contextmanager
    def _connection(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
        finally:
            db.close()  # An open transaction is rolled back on close.

    @contextmanager
    def _write_transaction(self):
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    @staticmethod
    def _booking(row):
        return Booking(row["id"], row["room_id"], row["user_id"],
                       datetime.fromisoformat(row["start"]),
                       datetime.fromisoformat(row["end"]), row["status"])

    @staticmethod
    def _require_room(db, room_id):
        if db.execute("SELECT id FROM rooms WHERE id = ?", (room_id,)).fetchone() is None:
            raise BookingError("ROOM_NOT_FOUND", "Room does not exist", 404)

    @classmethod
    def _get(cls, db, booking_id):
        row = db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        if row is None:
            raise BookingError("BOOKING_NOT_FOUND", "Booking does not exist", 404)
        return cls._booking(row)

    def create(self, booking):
        with self._write_transaction() as db:
            self._require_room(db, booking.room_id)
            clash = db.execute("""
                SELECT id FROM bookings
                WHERE room_id = ? AND status = 'ACTIVE' AND start < ? AND end > ?
                LIMIT 1
            """, (booking.room_id, booking.end.isoformat(timespec="seconds"),
                  booking.start.isoformat(timespec="seconds"))).fetchone()
            if clash is not None:
                raise BookingError("CONFLICT", "Room is already booked for this interval", 409)
            db.execute("""INSERT INTO bookings(id, room_id, user_id, start, end, status)
                          VALUES (?, ?, ?, ?, ?, ?)""",
                       (booking.id, booking.room_id, booking.user_id,
                        booking.start.isoformat(timespec="seconds"),
                        booking.end.isoformat(timespec="seconds"), ACTIVE))
        return booking

    def get(self, booking_id):
        with self._connection() as db:
            return self._get(db, booking_id)

    def list(self, room_id):
        with self._connection() as db:
            self._require_room(db, room_id)
            rows = db.execute("SELECT * FROM bookings WHERE room_id=? ORDER BY start,id", (room_id,))
            return [self._booking(row) for row in rows]

    def cancel(self, booking_id, user_id, now):
        with self._write_transaction() as db:
            existing = self._get(db, booking_id)
            validate_cancellation(existing, user_id, now)
            db.execute("UPDATE bookings SET status=? WHERE id=?", (CANCELLED, booking_id))
            updated = self._get(db, booking_id)
        return updated
