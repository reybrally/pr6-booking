from contextlib import contextmanager
from datetime import datetime
import json
from threading import Thread
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError

from booking.api import make_server

# Tests must use local loopback even if the workstation has an HTTP proxy.
client = build_opener(ProxyHandler({}))


def time_at(hour, minute=0, second=0, day=16):
    return datetime(2030, 1, day, hour, minute, second)


def payload(room="r1", user="u1", start="2030-01-16T10:00:00", end="2030-01-16T11:00:00"):
    return {"room_id": room, "user_id": user, "start": start, "end": end}


def call(base, method, path, body=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    request = Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        response = client.open(request, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.loads(response.read())


@contextmanager
def run_server(server):
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        thread.join(timeout=3)
        server.server_close()


@contextmanager
def api_server(service):
    with run_server(make_server(service)) as url:
        yield url


class CaptureNotifier:
    def __init__(self):
        self.bookings = []

    def send(self, booking):
        self.bookings.append(booking)
