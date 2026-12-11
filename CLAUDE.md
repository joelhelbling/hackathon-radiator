# Hackathon Radiator

A Raspberry Pi drives a projector. Hackathon participants (really: their AI
agents) `curl` single-file artifacts at it, and it rotates through them on
screen. The directory is called `paperhat_pi` for historical reasons; the
project and the GitHub repo are **Hackathon Radiator** (`hackathon-radiator`).

The repo is **public**. Never commit tokens, Wi-Fi details, IP addresses of the
venue network, or anything else personal.

## Layout

- `radiator/` – the Flask server. `app.py` (routes), `store.py` (SQLite +
  files on disk), `rotation.py` (which artifact shows next), `sniff.py`
  (what kind of file was uploaded), `config.py` (settings from env vars),
  `templates/` (display page, welcome slide, the `/skill` document).
- `tests/` – pytest suite. The server logic is tested here, on the Mac.
- `deploy/` – everything that turns the Pi into the appliance: the systemd
  unit, the kiosk session, `deploy.sh` (push code), `setup-pi.sh` (one-time
  root setup, run on the Pi).
- `eink/` – the boot-time IP display for the Pi's e-paper HAT, plus the
  SD-card installer used to bootstrap it. Independent of the radiator.

## The product rules (decided with Joel, don't relitigate)

- An artifact is ONE browser-displayable file: HTML with inline CSS/JS, or one
  image (PNG, JPEG, GIF, WebP, SVG). No companion assets are hosted.
- Anyone on the network may POST. The sender supplies a token of exactly 32
  hex characters; DELETE needs that token or the master token.
- Honor system: JavaScript is allowed. Artifacts are shown in a sandboxed
  iframe (`allow-scripts` only) and served with a `sandbox` CSP.
- One artifact per source IP per 2 minutes, unless that IP's recent artifact
  has been deleted (so people can revise).
- Limits: 2 MB HTML, 8 MB image.
- Rotation: ~15 s per slide. A never-shown artifact goes next; otherwise the
  pick is random, weighted by `0.5 ** (age / half-life)` with a floor, never
  the same slide twice running. The built-in welcome slide is always in the mix.
- Only the projector (requests from localhost) counts as "shown". Someone
  opening the display page on a laptop must not steal a new artifact's debut.
- The public name is `http://zero.local` (mDNS). Port 80.

## Commands

    uv run --with flask --with pytest pytest          # tests
    RADIATOR_PORT=8080 uv run --with flask python -m radiator   # run locally
    deploy/deploy.sh                                  # push to the Pi, restart, health-check

The Pi is `ssh paperhat` (user `pi`, passwordless sudo, hostname `zero`).

## The master token

The master token deletes any artifact. The server generates it the first time
it starts and stores it only on the Pi, in
`/var/lib/hackathon-radiator/master-token` (mode 600, owned by `pi`). It is
Joel's; never print it into the repo, a commit message, the `/skill` document
or anything served over HTTP. To use it:

    MASTER=$(ssh paperhat cat /var/lib/hackathon-radiator/master-token)
    curl http://zero.local/artifacts                      # find the id
    curl -X DELETE http://zero.local/artifacts/<id> -H "X-Token: $MASTER"

Deleting that file and restarting the service issues a new one. Participants'
own tokens are stored only as SHA-256 hashes, so they cannot be recovered; the
master token is the way to remove an artifact whose owner lost theirs.

## The Pi, and why the code looks the way it does

- Raspberry Pi **Zero 2 W: 512 MB RAM**, 32-bit Raspberry Pi OS trixie,
  Python 3.13, Flask 3.1 and Chromium from apt. **No pip installs on the Pi**:
  the server uses only Flask and the standard library, served by Werkzeug's
  threaded server. That is a deliberate fit for "a few friends at a hackathon".
- Memory is the constraint. The display page keeps exactly one artifact loaded,
  and reloads itself periodically. Don't add preloading or crossfades that hold
  two artifacts at once.
- Code lives in `/opt/hackathon-radiator`, state in
  `/var/lib/hackathon-radiator` (`radiator.db`, `artifacts/`, `master-token`).
- The kiosk is its own lightdm session (`radiator-kiosk`): bare labwc plus a
  loop that keeps Chromium running. It is not the Raspberry Pi desktop.
- The display page reloads when the server's `build` id changes, so a deploy
  refreshes the projector by itself.

## Working conventions

- Keep the server boring and small. No new dependencies without a good reason.
- Every behaviour in "product rules" has a test; change them together.
- `/skill` is the product's user interface for agents. When the API changes,
  update `radiator/templates/skill.md` in the same commit.
- Verify on the real Pi after deploying: `curl http://zero.local/healthz`, post
  something, and check the kiosk is still up (`deploy/deploy.sh` does the
  first two).
- Joel likes small, explained steps and plain language; he is a Ruby person
  reading Python.

## Known issues

- Boot takes about a minute to the server and 80 seconds to the first slide.
  It used to take 4 minutes: a leftover `ip=...usb0` parameter in the Pi's
  `/boot/firmware/cmdline.txt` made the initramfs wait 180 s for a USB network
  link. It was removed on 2026-12-10 (original kept beside it as
  `cmdline.txt.before-ip-removal`). USB gadget networking is no longer relied on.
- **How `zero.local` is advertised is deliberate; read `deploy/publish-name.sh`
  before touching it.** Advertising the Pi's real IPv6 addresses broke some
  participants' agents (they had to force IPv4). Advertising IPv4 alone made
  macOS wait 5 s per lookup for an IPv6 answer. The fix is two hand-published
  records: the IPv4 address and its IPv4-mapped IPv6 form. avahi's own address
  publishing is off (`publish-addresses=no`), so if `/etc/avahi/hosts` lacks
  the `# radiator` lines the name will not resolve at all. A NetworkManager
  dispatcher script rewrites them when the address changes. The server itself
  listens on both families.
- The USB gadget network (`usb0`, 192.168.7.x) is switched off by
  `setup-pi.sh`. That range overlapped the venue Wi-Fi's /22, so the Pi would
  have answered Wi-Fi laptops in 192.168.7.x down the USB cable.
- Chromium's GPU process fails to start on this Pi (it wants GLES 3) and falls
  back to software rendering. It works; heavy animation will be slow.
- When verifying the projector with `grim` over SSH, a black screenshot usually
  means it was taken mid-fade. Take another.
