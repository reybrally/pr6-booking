"""System: HTTP, бизнес-логика и реальный файл SQLite; уведомления заменены."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import tempfile
import unittest
from pathlib import Path
from booking.storage import SQLiteRepository
from booking.service import BookingService
from tests.helpers import CaptureNotifier, api_server, call, payload, time_at


class TestSystem(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "booking.sqlite3"
        self.now = time_at(9)
        self.notifier = CaptureNotifier()

    def service(self):
        return BookingService(SQLiteRepository(self.db), self.notifier, lambda:self.now)

    def create(self, url, **kwargs):
        return call(url,"POST","/bookings",payload(**kwargs))

    def test_S01_create_read_restart_and_list(self):
        with api_server(self.service()) as url:
            code, first = self.create(url)
            self.assertEqual(201, code)
            self.assertEqual(201, self.create(url,room="r2")[0])
        with api_server(self.service()) as url:
            status, data = call(url,"GET","/bookings/"+ first["id"])
            self.assertEqual(200,status)
            self.assertEqual({k:v for k,v in first.items() if k!="notification_status"},data)
            self.assertEqual([data],call(url,"GET","/rooms/r1/bookings")[1])
        self.assertEqual(2,len(self.notifier.bookings))

    def test_S02_overlap_touching_and_other_room(self):
        with api_server(self.service()) as url:
            self.assertEqual(201,self.create(url)[0])
            self.assertEqual(409,self.create(url,start="2030-01-16T10:30:00",end="2030-01-16T11:30:00")[0])
            self.assertEqual(201,self.create(url,start="2030-01-16T11:00:00",end="2030-01-16T12:00:00")[0])
            self.assertEqual(201,self.create(url,room="r2")[0])
            self.assertEqual(2,len(call(url,"GET","/rooms/r1/bookings")[1]))
        self.assertEqual(3,len(self.notifier.bookings))

    def test_S03_cancel_and_rebook_after_restart(self):
        with api_server(self.service()) as url:
            _, first = self.create(url)
            path = "/bookings/"+first["id"]+"/cancel"
            self.assertEqual(200,call(url,"POST",path,{"user_id":"u1"})[0])
            self.assertEqual(409,call(url,"POST",path,{"user_id":"u1"})[0])
        with api_server(self.service()) as url:
            code, second = self.create(url,user="u2")
            self.assertEqual(201,code)
            self.assertNotEqual(first["id"],second["id"])
            entries = call(url,"GET","/rooms/r1/bookings")[1]
            self.assertEqual({first["id"]:"CANCELLED",second["id"]:"ACTIVE"},{x["id"]:x["status"] for x in entries})
        self.assertEqual(2,len(self.notifier.bookings))

    def test_S04_forbidden_cancellation(self):
        with api_server(self.service()) as url:
            _, first = self.create(url)
            path = "/bookings/"+first["id"]
            self.assertEqual(403,call(url,"POST",path+"/cancel",{"user_id":"u2"})[0])
            for now in (time_at(10),time_at(10,0,1)):
                self.now = now
                self.assertEqual(409,call(url,"POST",path+"/cancel",{"user_id":"u1"})[0])
            self.assertEqual("ACTIVE",call(url,"GET",path)[1]["status"])

    def test_S05_invalid_request_no_storage_or_notify(self):
        with api_server(self.service()) as url:
            self.assertEqual(422,self.create(url,end="2030-01-16T10:29:59")[0])
            self.assertEqual(422,self.create(url,start="2030-01-16T07:59:59",end="2030-01-16T08:30:00")[0])
            self.assertEqual([],call(url,"GET","/rooms/r1/bookings")[1])
            self.assertEqual([],self.notifier.bookings)
            self.assertEqual(201,self.create(url,end="2030-01-16T10:30:00")[0])
        self.assertEqual(1,len(self.notifier.bookings))

    def test_S06_unknown_identifiers(self):
        with api_server(self.service()) as url:
            status, error = self.create(url,room="missing")
            self.assertEqual((404,"ROOM_NOT_FOUND"),(status,error["code"]))
            self.assertEqual(404,call(url,"GET","/rooms/missing/bookings")[0])
            self.assertEqual(404,call(url,"GET","/bookings/missing")[0])
            self.assertEqual(404,call(url,"POST","/bookings/missing/cancel",{"user_id":"u1"})[0])
            self.assertEqual(422,self.create(url,user=" ")[0])
        self.assertEqual([],self.notifier.bookings)

    def test_S07_two_concurrent_bookings_same_interval(self):
        with api_server(self.service()) as first, api_server(self.service()) as second:
            barrier = Barrier(2)
            def compete(url,user):
                barrier.wait(timeout=3)
                return self.create(url,user=user)[0]
            with ThreadPoolExecutor(max_workers=2) as pool:
                a = pool.submit(compete,first,"u1")
                b = pool.submit(compete,second,"u2")
                self.assertEqual([201,409],sorted([a.result(timeout=6),b.result(timeout=6)]))
            self.assertEqual(1,len(call(first,"GET","/rooms/r1/bookings")[1]))
        self.assertEqual(1,len(self.notifier.bookings))

    def test_S08_two_concurrent_cancel_requests(self):
        with api_server(self.service()) as first, api_server(self.service()) as second:
            _, booking = self.create(first)
            path = "/bookings/"+booking["id"]+"/cancel"
            barrier = Barrier(2)
            def cancel(url):
                barrier.wait(timeout=3)
                return call(url,"POST",path,{"user_id":"u1"})[0]
            with ThreadPoolExecutor(max_workers=2) as pool:
                a,b = pool.submit(cancel,first),pool.submit(cancel,second)
                self.assertEqual([200,409],sorted([a.result(timeout=6),b.result(timeout=6)]))
            self.assertEqual("CANCELLED",call(first,"GET","/bookings/"+booking["id"])[1]["status"])
        self.assertEqual(1,len(self.notifier.bookings))
