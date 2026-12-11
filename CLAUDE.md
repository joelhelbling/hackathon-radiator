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

- **Boot takes about 4 minutes, 3 of them wasted.** `cmdline.txt` on the Pi has
  an `ip=192.168.7.2::...:usb0:off` parameter left over from the USB gadget
  setup; the initramfs waits 180 s for a `usb0` link that isn't there. Removing
  that parameter should fix it (not done yet: it needs Joel's go-ahead and a
  reboot to verify).
- A client can reach the Pi over IPv4 or IPv6, so the per-address cooldown may
  see one laptop as two addresses. Accepted under the honor system.
- Chromium's GPU process fails to start on this Pi (it wants GLES 3) and falls
  back to software rendering. It works; heavy animation will be slow.
- When verifying the projector with `grim` over SSH, a black screenshot usually
  means it was taken mid-fade. Take another.
