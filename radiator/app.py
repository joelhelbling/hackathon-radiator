"""The Hackathon Radiator web server.

    GET    /                 the display page the projector shows
    GET    /skill            instructions for agents (Markdown)
    POST   /artifacts        upload an artifact
    GET    /artifacts        list what is in rotation (JSON)
    GET    /artifacts/<id>   the artifact itself
    DELETE /artifacts/<id>   remove it (needs its token, or the master token)
    GET    /api/next         which slide to show next (used by the display page)
"""
import random
import re
import time

from flask import Flask, Response, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException

from .config import Config
from .rotation import WELCOME_ID, choose
from .sniff import sniff
from .store import Store, public

TOKEN_RE = re.compile(r"[0-9a-fA-F]{32}")
LOCAL_ADDRESSES = {"127.0.0.1", "::1"}
FORM_TYPES = ("application/x-www-form-urlencoded",)


def create_app(config=None, clock=time.time, rng=random):
    cfg = config or Config.from_env()
    app = Flask(__name__)
    # Enough headroom over the largest artifact for the multipart wrapping.
    app.config["MAX_CONTENT_LENGTH"] = max(cfg.max_html_bytes, cfg.max_image_bytes) + 64 * 1024
    app.json.sort_keys = False
    store = Store(cfg.data_dir)
    build = str(int(clock()))            # changes on restart; the display reloads on change
    state = {"display": cfg.default_display}

    # ------------------------------------------------------------ helpers

    def client_ip():
        ip = request.remote_addr or ""
        return ip[7:] if ip.startswith("::ffff:") else ip   # IPv4 seen through IPv6

    def is_projector():
        return client_ip() in LOCAL_ADDRESSES

    def base_url():
        """The address this caller used to reach us, so the commands we print work for them."""
        return request.host_url.rstrip("/")

    def error(status, message, hint=None, **extra):
        body = {"error": message}
        if hint:
            body["hint"] = hint
        body.update(extra)
        return jsonify(body), status

    def supplied_token():
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return (request.headers.get("X-Token") or request.values.get("token") or "").strip()

    def label(name):
        """A title or author: one line, no control characters, at most 80 characters."""
        raw = request.values.get(name) or request.headers.get("X-" + name.title()) or ""
        return " ".join("".join(c for c in raw if c.isprintable() or c.isspace()).split())[:80]

    def describe(artifact):
        return dict(public(artifact), url="%s/artifacts/%s" % (base_url(), artifact["id"]))

    # ------------------------------------------------------------ pages

    @app.get("/")
    def display():
        return render_template("display.html", skill_command="curl %s/skill" % cfg.public_url)

    @app.get("/welcome")
    def welcome():
        return render_template("welcome.html", skill_command="curl %s/skill" % cfg.public_url)

    @app.get("/skill")
    @app.get("/skill.md")
    def skill():
        text = render_template(
            "skill.md", base=base_url(), display=state["display"],
            seconds=round(cfg.slide_seconds), cooldown=round(cfg.cooldown_seconds),
            half_life=round(cfg.half_life_minutes),
            max_html_mb=cfg.max_html_bytes // (1024 * 1024),
            max_image_mb=cfg.max_image_bytes // (1024 * 1024))
        return Response(text, mimetype="text/markdown")

    @app.get("/healthz")
    def healthz():
        return jsonify(ok=True, build=build, artifacts=len(store.all()))

    # ------------------------------------------------------------ rotation

    @app.get("/api/next")
    def next_slide():
        projector = is_projector()
        if projector and request.args.get("w") and request.args.get("h"):
            state["display"] = "%sx%s" % (request.args["w"][:5], request.args["h"][:5])
        artifacts = store.all()
        slide_id = choose(artifacts, request.args.get("after") or None, clock(), cfg, rng,
                          debuts=projector)
        slide = {"id": WELCOME_ID, "kind": "html", "url": "/welcome", "title": "", "author": ""}
        if slide_id != WELCOME_ID:
            artifact = next(a for a in artifacts if a["id"] == slide_id)
            if projector:
                store.mark_shown(slide_id, clock())
            slide = {"id": slide_id, "kind": artifact["kind"], "url": "/artifacts/" + slide_id,
                     "title": artifact["title"], "author": artifact["author"]}
        slide.update(seconds=cfg.slide_seconds, build=build)
        response = jsonify(slide)
        response.headers["Cache-Control"] = "no-store"
        return response

    # ------------------------------------------------------------ artifacts

    @app.get("/artifacts")
    def list_artifacts():
        return jsonify(artifacts=[describe(a) for a in store.all()])

    @app.post("/artifacts")
    def create_artifact():
        token = supplied_token()
        if not TOKEN_RE.fullmatch(token):
            return error(400, "A token of exactly 32 hexadecimal characters is required.",
                         "Generate one with `openssl rand -hex 16`, keep it, and send it as "
                         "`-H 'X-Token: <token>'`. You need the same token to delete.")

        now = clock()
        ip = client_ip()
        recent = store.latest_from(ip)
        if recent and now - recent["created_at"] < cfg.cooldown_seconds:
            wait = int(cfg.cooldown_seconds - (now - recent["created_at"])) + 1
            response = error(
                429, "One artifact per %d seconds from each address." % cfg.cooldown_seconds,
                "Wait %d seconds, or delete your previous artifact (%s) to post a revision "
                "right away." % (wait, recent["id"]), retry_after=wait, previous=recent["id"])
            response[0].headers["Retry-After"] = str(wait)
            return response

        if request.mimetype in FORM_TYPES:
            return error(400, "The file arrived as form-encoded text, which mangles it.",
                         "Use `-F file=@yourfile` (not `-d`), or `--data-binary @yourfile` "
                         "with a `Content-Type: text/html` header.")
        upload = request.files.get("file") or next(iter(request.files.values()), None)
        data = upload.read() if upload else request.get_data()
        if not data:
            return error(400, "No file received.", "Send it with `-F file=@yourfile`.")

        detected = sniff(data)
        if not detected:
            return error(415, "Not a file this screen can show.",
                         "Send one HTML file, or one PNG, JPEG, GIF, WebP or SVG image.")
        kind, mime, ext = detected
        limit = cfg.max_html_bytes if kind == "html" else cfg.max_image_bytes
        if len(data) > limit:
            return too_large(kind, limit)

        artifact = store.add(data, kind, mime, ext, token, ip, label("title"), label("author"),
                             now=now)
        body = describe(artifact)
        body["message"] = "Accepted. It will appear on the projector within a slide or two."
        body["delete"] = "curl -4 -X DELETE -H 'X-Token: %s' %s" % (token, body["url"])
        return jsonify(body), 201

    def too_large(kind, limit):
        return error(413, "Too big: %s artifacts may be at most %d MB."
                     % ("HTML" if kind == "html" else "image", limit // (1024 * 1024)))

    @app.get("/artifacts/<artifact_id>")
    def show_artifact(artifact_id):
        artifact = store.get(artifact_id)
        if not artifact:
            return error(404, "No such artifact.")
        response = send_file(store.path_for(artifact), mimetype=artifact["mime"], max_age=300)
        # Artifacts are strangers' code. The sandbox gives each one a throwaway
        # origin: scripts may run, but cannot reach this server's pages or cookies.
        response.headers["Content-Security-Policy"] = (
            "sandbox allow-scripts" if artifact["kind"] == "html" else "sandbox")
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.delete("/artifacts/<artifact_id>")
    def delete_artifact(artifact_id):
        artifact = store.get(artifact_id)
        if not artifact:
            return error(404, "No such artifact.", "It may already have been deleted.")
        if not store.may_delete(artifact, supplied_token()):
            return error(403, "That token does not match this artifact.",
                         "Send the token you posted it with as `-H 'X-Token: <token>'`.")
        store.delete(artifact)
        return jsonify(deleted=artifact_id, message="Removed from the rotation.")

    # ------------------------------------------------------------ errors

    @app.errorhandler(HTTPException)
    def http_error(e):
        if e.code == 413:
            return error(413, "Too big: at most %d MB for HTML and %d MB for images."
                         % (cfg.max_html_bytes // (1024 * 1024),
                            cfg.max_image_bytes // (1024 * 1024)))
        return error(e.code, e.name, "See %s/skill for how to use this server." % base_url())

    return app
