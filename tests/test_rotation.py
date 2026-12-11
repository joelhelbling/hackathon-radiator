import random
from collections import Counter

from conftest import PNG
from radiator.config import Config
from radiator.rotation import WELCOME_ID, choose, weight
from radiator.sniff import sniff

CFG = Config()
HALF_LIFE = CFG.half_life_minutes * 60


def art(artifact_id, age=0.0, shown=True, now=10_000.0):
    return {"id": artifact_id, "created_at": now - age,
            "first_shown_at": now if shown else None}


def tally(artifacts, last_id=None, runs=20_000, **kwargs):
    rng = random.Random(1)
    return Counter(choose(artifacts, last_id, 10_000.0, CFG, rng, **kwargs) for _ in range(runs))


# ---------------------------------------------------------------- weights

def test_weight_halves_every_half_life_down_to_a_floor():
    assert weight(0, HALF_LIFE, 0.05) == 1.0
    assert weight(HALF_LIFE, HALF_LIFE, 0.05) == 0.5
    assert weight(2 * HALF_LIFE, HALF_LIFE, 0.05) == 0.25
    assert weight(100 * HALF_LIFE, HALF_LIFE, 0.05) == 0.05
    assert weight(-5, HALF_LIFE, 0.05) == 1.0          # clock skew must not explode


# ---------------------------------------------------------------- choosing

def test_empty_room_shows_the_welcome_slide_forever():
    assert choose([], None, 0, CFG, random.Random()) == WELCOME_ID
    assert choose([], WELCOME_ID, 0, CFG, random.Random()) == WELCOME_ID


def test_a_new_artifact_goes_next_oldest_first():
    arts = [art("old", age=3000), art("new2", age=5, shown=False), art("new1", age=9, shown=False)]
    assert choose(arts, "old", 10_000.0, CFG, random.Random()) == "new1"


def test_never_the_same_slide_twice_running():
    arts = [art("a"), art("b", age=HALF_LIFE)]
    assert "a" not in tally(arts, last_id="a")
    assert WELCOME_ID not in tally(arts, last_id=WELCOME_ID)
    # ...even a brand-new one that happens to be on screen already
    assert choose([art("a", shown=False)], "a", 10_000.0, CFG, random.Random()) == WELCOME_ID


def test_newer_artifacts_come_up_more_often():
    counts = tally([art("fresh"), art("hour_old", age=3 * HALF_LIFE)])
    ratio = counts["fresh"] / counts["hour_old"]
    assert 7 < ratio < 9                                # 1.0 against 0.125
    assert counts[WELCOME_ID] > 0


def test_old_artifacts_still_surface():
    counts = tally([art("fresh"), art("ancient", age=1000 * HALF_LIFE)])
    assert counts["ancient"] > 500                      # floor of 0.05 in about 1.15


def test_laptop_viewers_get_no_debuts():
    arts = [art("seen"), art("unseen", shown=False)]
    counts = tally(arts, debuts=False)
    assert counts["seen"] > 0 and counts["unseen"] > 0  # plain weighted pick


# ---------------------------------------------------------------- through the server

def test_projector_debut_then_marked_shown(radiator):
    first = radiator.post(ip="10.0.0.1").get_json()["id"]
    second = radiator.post(ip="10.0.0.2").get_json()["id"]
    assert radiator.next()["id"] == first
    assert radiator.next(after=first)["id"] == second
    shown = {a["id"]: a["shown_count"] for a in radiator.get("/artifacts").get_json()["artifacts"]}
    assert shown == {first: 1, second: 1}


def test_laptop_viewer_does_not_steal_the_debut(radiator):
    artifact_id = radiator.post().get_json()["id"]
    for _ in range(5):
        radiator.next(ip="10.0.0.50")
    listing = radiator.get("/artifacts").get_json()["artifacts"]
    assert listing[0]["first_shown_at"] is None
    assert radiator.next()["id"] == artifact_id         # the projector still gets it first


def test_next_describes_the_slide(radiator):
    radiator.post(PNG, title="Chart", author="Grace")
    slide = radiator.next()
    assert slide["kind"] == "image" and slide["url"].startswith("/artifacts/")
    assert slide["title"] == "Chart" and slide["author"] == "Grace"
    assert slide["seconds"] == 15.0 and slide["build"]
    assert radiator.next()["id"] in (slide["id"], WELCOME_ID)   # empty `after`: anything goes


def test_projector_reports_its_size_to_the_skill(radiator):
    radiator.client.get("/api/next?w=1920&h=1080", environ_base={"REMOTE_ADDR": "127.0.0.1"})
    assert "1920x1080" in radiator.get("/skill").get_data(as_text=True)
    radiator.client.get("/api/next?w=640&h=480", environ_base={"REMOTE_ADDR": "10.0.0.9"})
    assert "1920x1080" in radiator.get("/skill").get_data(as_text=True)


# ---------------------------------------------------------------- sniffing

def test_sniffing():
    assert sniff(b"\xff\xd8\xff\xe0 jpeg")[1] == "image/jpeg"
    assert sniff(b"GIF89a....")[1] == "image/gif"
    assert sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 ")[1] == "image/webp"
    assert sniff(b'<?xml version="1.0"?>\n<!-- hi -->\n<svg xmlns="http://www.w3.org/2000/svg"/>')[1] == "image/svg+xml"
    assert sniff(b"<svg viewBox='0 0 1 1'></svg>")[0] == "image"
    assert sniff(b"\xef\xbb\xbf<!DOCTYPE html><html></html>")[0] == "html"
    assert sniff(b"<div><svg></svg></div>")[0] == "html"      # HTML that contains an SVG
    assert sniff(b"<style>body{}</style><h1>hi</h1>")[0] == "html"
    assert sniff(b"%PDF-1.7") is None
    assert sniff(b"\x00\x01\x02\xff") is None
    assert sniff(b"") is None
