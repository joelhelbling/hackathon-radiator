import io
import random

import pytest

from radiator import create_app
from radiator.config import Config

HTML = b"<!doctype html><html><body><h1>Hello, room</h1></body></html>"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
TOKEN = "0123456789abcdef0123456789abcdef"
OTHER_TOKEN = "f" * 32


class Clock:
    """A clock the tests can wind forward."""

    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class Radiator:
    """A test client with shortcuts for the things participants do."""

    def __init__(self, app, clock, cfg):
        self.app, self.clock, self.cfg = app, clock, cfg
        self.client = app.test_client()

    def post(self, data=HTML, token=TOKEN, ip="10.0.0.1", name="slide.html", **fields):
        form = dict(fields, file=(io.BytesIO(data), name))
        headers = {"X-Token": token} if token is not None else {}
        return self.client.post("/artifacts", data=form, headers=headers,
                                environ_base={"REMOTE_ADDR": ip})

    def delete(self, artifact_id, token=TOKEN, ip="10.0.0.1"):
        return self.client.delete("/artifacts/" + artifact_id, headers={"X-Token": token},
                                  environ_base={"REMOTE_ADDR": ip})

    def next(self, after="", ip="127.0.0.1"):
        return self.client.get("/api/next?after=" + after,
                               environ_base={"REMOTE_ADDR": ip}).get_json()

    def get(self, path, **kwargs):
        return self.client.get(path, **kwargs)


@pytest.fixture
def radiator(tmp_path):
    clock = Clock()
    cfg = Config(data_dir=str(tmp_path))
    return Radiator(create_app(cfg, clock=clock, rng=random.Random(42)), clock, cfg)
