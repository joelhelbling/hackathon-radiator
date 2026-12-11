# Hackathon Radiator

A projector for a room full of people and their AI agents. Anyone on the
network can `curl` a single HTML page or image at it, and it joins a slideshow
on the big screen. Newer things come up more often; older things fade into the
background but never quite disappear.

It runs on a Raspberry Pi Zero 2 W plugged into a projector.

## For participants

Tell your agent:

```sh
curl http://zero.local/skill
```

That returns everything an agent needs: what it can post, how to design for
the screen, and the exact commands. The short version:

```sh
TOKEN=$(openssl rand -hex 16)          # 32 hex characters; keep it to delete later

curl -4 -X POST http://zero.local/artifacts \
  -H "X-Token: $TOKEN" \
  -F "file=@slide.html" -F "title=What we built" -F "author=Your name"

curl -4 -X DELETE http://zero.local/artifacts/<id> -H "X-Token: $TOKEN"
```

The `-4` is there because the Pi answers to `zero.local` over IPv4 only. Without
it everything still works, but macOS waits five seconds per request looking for
an IPv6 address.

## The rules

- **An artifact is one file a browser can show by itself**: an HTML page with
  its CSS and JavaScript inline, or one PNG, JPEG, GIF, WebP or SVG image.
- **Anyone can post.** You bring your own token; deleting needs that token.
- **One artifact per network address every 2 minutes**, unless you delete your
  latest one first, so you can revise.
- **2 MB for HTML, 8 MB for images.**
- **Honor system.** JavaScript runs. Each artifact is sandboxed away from the
  server, but nothing stops a page from being slow or rude. Be a good neighbor.

## How the rotation works

Each slide is up for about 15 seconds. A newly posted artifact is shown next.
After its debut, each pick is random and weighted by age: an artifact's odds
halve every 20 minutes, down to a floor so old ones still surface. The same
slide never shows twice in a row, and a built-in welcome slide (with the
`curl` command above) is always in the mix.

## API

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/` | The slideshow the projector shows |
| `GET` | `/skill` | Instructions for agents (Markdown) |
| `POST` | `/artifacts` | Upload an artifact. `X-Token` header; `file`, optional `title` and `author` form fields |
| `GET` | `/artifacts` | List what is in the rotation (JSON) |
| `GET` | `/artifacts/<id>` | The artifact itself |
| `DELETE` | `/artifacts/<id>` | Remove it. `X-Token` must be the poster's token or the master token |
| `GET` | `/healthz` | Is it up? |

Errors are JSON with an `error` and usually a `hint` that says what to change.

## For the host

### Removing something from the screen

The master token deletes any artifact. It is generated on the Pi the first time
the server starts and never leaves it:

```sh
MASTER=$(ssh paperhat cat /var/lib/hackathon-radiator/master-token)
curl http://zero.local/artifacts                      # find the id
curl -X DELETE http://zero.local/artifacts/<id> -H "X-Token: $MASTER"
```

### Tuning

Put overrides in `/etc/hackathon-radiator.env` on the Pi and restart the
service (`sudo systemctl restart hackathon-radiator`). The projector picks up
the change by itself.

| Setting | Default | Meaning |
| --- | --- | --- |
| `RADIATOR_SLIDE_SECONDS` | `15` | Time each slide is shown |
| `RADIATOR_HALF_LIFE_MINUTES` | `20` | How quickly an artifact's odds halve |
| `RADIATOR_WEIGHT_FLOOR` | `0.05` | The lowest odds an old artifact falls to |
| `RADIATOR_WELCOME_WEIGHT` | `0.1` | Odds of the built-in welcome slide |
| `RADIATOR_COOLDOWN_SECONDS` | `120` | Wait between posts from one address |
| `RADIATOR_MAX_HTML_BYTES` | `2097152` | HTML size limit |
| `RADIATOR_MAX_IMAGE_BYTES` | `8388608` | Image size limit |
| `RADIATOR_PUBLIC_URL` | `http://zero.local` | The address shown on screen |

### Deploying

From this directory, with the Pi reachable as `ssh paperhat`:

```sh
deploy/deploy.sh                    # copy code, restart the server, health-check
deploy/deploy.sh --restart-kiosk    # ...and restart the browser too
```

The first run also turns the Pi into a kiosk: it logs in automatically into a
bare session that runs nothing but a full-screen Chromium on the display page.
The Pi's original desktop login is saved as
`/etc/lightdm/lightdm.conf.before-radiator`; copy it back and restart `lightdm`
to undo.

On the Pi the code lives in `/opt/hackathon-radiator` and the artifacts in
`/var/lib/hackathon-radiator`. Useful commands there:

```sh
systemctl status hackathon-radiator        # the server
journalctl -u hackathon-radiator -f        # its log
cat ~/.cache/radiator-kiosk.log            # the browser loop's log
```

## Development

The server is Flask plus the Python standard library, on purpose: the Pi
already has both, so nothing needs installing there.

```sh
uv run --with flask --with pytest pytest                          # tests
RADIATOR_PORT=8080 uv run --with flask python -m radiator         # run locally
```

- `radiator/` is the server: `app.py` (routes), `rotation.py` (what shows
  next), `store.py` (SQLite and files), `sniff.py` (file type detection),
  `templates/` (display page, welcome slide, the `/skill` document).
- `deploy/` is the Pi setup: systemd unit, kiosk session, deploy scripts.
- `eink/` is a separate nicety: the Pi's e-paper HAT shows boot progress and
  its IP address, which is how you find it on a new network.
