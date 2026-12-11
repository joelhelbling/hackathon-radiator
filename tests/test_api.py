import os

from conftest import HTML, OTHER_TOKEN, PNG, TOKEN


def test_post_html_then_fetch_it(radiator):
    r = radiator.post(title="What we built", author="Ada")
    assert r.status_code == 201
    body = r.get_json()
    assert body["kind"] == "html" and body["title"] == "What we built" and body["author"] == "Ada"
    assert body["url"].endswith("/artifacts/" + body["id"])
    assert TOKEN in body["delete"]

    served = radiator.get("/artifacts/" + body["id"])
    assert served.data == HTML
    assert served.mimetype == "text/html"
    assert served.headers["Content-Security-Policy"] == "sandbox allow-scripts"


def test_post_image_is_recognised_whatever_it_is_called(radiator):
    body = radiator.post(PNG, name="definitely.html").get_json()
    assert body["kind"] == "image"
    served = radiator.get("/artifacts/" + body["id"])
    assert served.mimetype == "image/png"
    assert served.headers["Content-Security-Policy"] == "sandbox"


def test_raw_body_upload(radiator):
    r = radiator.client.post("/artifacts", data=HTML, content_type="text/html",
                             headers={"X-Token": TOKEN, "X-Title": "Raw"})
    assert r.status_code == 201 and r.get_json()["title"] == "Raw"


def test_token_must_be_32_hex_characters(radiator):
    for bad in (None, "", "short", "g" * 32, "a" * 31, "a" * 33):
        r = radiator.post(token=bad)
        assert r.status_code == 400, bad
        assert "openssl rand -hex 16" in r.get_json()["hint"]


def test_rejects_things_a_browser_cannot_show(radiator):
    assert radiator.post(b"PK\x03\x04 a zip file", name="a.zip").status_code == 415
    assert radiator.post(b"just some words", name="a.txt").status_code == 415


def test_form_encoded_upload_gets_a_helpful_error(radiator):
    r = radiator.client.post("/artifacts", data=HTML, headers={"X-Token": TOKEN},
                             content_type="application/x-www-form-urlencoded")
    assert r.status_code == 400 and "-F file=@" in r.get_json()["hint"]


def test_size_limits_differ_by_kind(radiator):
    too_much_html = b"<html>" + b"x" * radiator.cfg.max_html_bytes
    assert radiator.post(too_much_html).status_code == 413
    big_image = PNG + b"\x00" * radiator.cfg.max_html_bytes      # fine for an image
    assert radiator.post(big_image, ip="10.0.0.2").status_code == 201
    huge = PNG + b"\x00" * (radiator.cfg.max_image_bytes + 100_000)
    assert radiator.post(huge, ip="10.0.0.3").status_code == 413


def test_title_and_author_are_tidied(radiator):
    body = radiator.post(title="  two\nlines\t " + "x" * 200, author="\x07Bob").get_json()
    assert body["title"].startswith("two lines x") and len(body["title"]) == 80
    assert body["author"] == "Bob"


def test_listing_never_leaks_tokens_or_addresses(radiator):
    radiator.post()
    listing = radiator.get("/artifacts").get_json()["artifacts"]
    assert len(listing) == 1
    assert not {"token_hash", "ip", "ext"} & set(listing[0])


# ---------------------------------------------------------------- deleting

def test_owner_can_delete(radiator):
    artifact_id = radiator.post().get_json()["id"]
    assert radiator.delete(artifact_id).status_code == 200
    assert radiator.get("/artifacts/" + artifact_id).status_code == 404
    assert os.listdir(os.path.join(radiator.cfg.data_dir, "artifacts")) == []


def test_wrong_token_cannot_delete(radiator):
    artifact_id = radiator.post().get_json()["id"]
    assert radiator.delete(artifact_id, token=OTHER_TOKEN).status_code == 403
    assert radiator.delete(artifact_id, token="").status_code == 403
    assert radiator.get("/artifacts/" + artifact_id).status_code == 200


def test_master_token_deletes_anything(radiator):
    artifact_id = radiator.post().get_json()["id"]
    with open(os.path.join(radiator.cfg.data_dir, "master-token")) as f:
        master = f.read().strip()
    assert len(master) == 32
    assert radiator.delete(artifact_id, token=master, ip="10.9.9.9").status_code == 200


def test_token_is_case_insensitive(radiator):
    artifact_id = radiator.post(token=TOKEN.upper()).get_json()["id"]
    assert radiator.delete(artifact_id, token=TOKEN.lower()).status_code == 200


def test_deleting_something_that_is_gone(radiator):
    assert radiator.delete("nope").status_code == 404


# ---------------------------------------------------------------- the two-minute rule

def test_second_post_from_same_address_must_wait(radiator):
    first = radiator.post().get_json()
    r = radiator.post()
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "121"
    assert first["id"] in r.get_json()["hint"]

    radiator.clock.advance(119)
    assert radiator.post().status_code == 429
    radiator.clock.advance(2)
    assert radiator.post().status_code == 201


def test_other_addresses_are_not_held_up(radiator):
    assert radiator.post(ip="10.0.0.1").status_code == 201
    assert radiator.post(ip="10.0.0.2").status_code == 201


def test_deleting_lifts_the_wait_so_you_can_revise(radiator):
    first = radiator.post().get_json()
    assert radiator.post().status_code == 429
    assert radiator.delete(first["id"]).status_code == 200
    assert radiator.post().status_code == 201


def test_ipv4_through_ipv6_counts_as_the_same_address(radiator):
    assert radiator.post(ip="::ffff:10.0.0.1").status_code == 201
    assert radiator.post(ip="10.0.0.1").status_code == 429


# ---------------------------------------------------------------- pages

def test_skill_tells_agents_what_they_need(radiator):
    r = radiator.get("/skill", base_url="http://zero.local")
    assert r.mimetype == "text/markdown"
    text = r.get_data(as_text=True)
    for needle in ("http://zero.local/artifacts", "openssl rand -hex 16", "X-Token",
                   "-X DELETE", "120 seconds", "2 MB", "8 MB", "1280x800", "15 seconds"):
        assert needle in text, needle


def test_skill_uses_the_address_the_caller_used(radiator):
    text = radiator.get("/skill", base_url="http://192.0.2.7").get_data(as_text=True)
    assert "http://192.0.2.7/artifacts" in text


def test_display_and_welcome_show_the_skill_command(radiator):
    for path in ("/", "/welcome"):
        assert "curl http://zero.local/skill" in radiator.get(path).get_data(as_text=True)


def test_unknown_path_points_at_the_skill(radiator):
    r = radiator.get("/nothing-here")
    assert r.status_code == 404 and "/skill" in r.get_json()["hint"]


def test_survives_a_restart(radiator, tmp_path):
    from radiator import create_app
    artifact_id = radiator.post().get_json()["id"]
    reborn = create_app(radiator.cfg).test_client()
    assert reborn.get("/artifacts/" + artifact_id).data == HTML
