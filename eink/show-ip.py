#!/usr/bin/env python3
"""Show boot progress, then this Pi's IP address, on a Waveshare 2.13" e-Paper
HAT (250x122, B/W).

Runs at boot from show-ip.service and draws, in order:
  1. "Starting"            as soon as the service starts - a sign of life
  2. the Wi-Fi IP address  once Wi-Fi is up, or "No Wi-Fi" with the reason
  x. "ERROR" and the message, if anything goes wrong along the way

Deliberately self-contained: it talks to the panel over /dev/spidev0.0
directly and needs no pip packages, so it works on a Pi that has no network
yet. Pillow is used for nicer text when present; otherwise a built-in 5x7 font
is used.

Everything it does is appended to /boot/firmware/show-ip.log, which is on the
FAT partition, so the log can be read by putting the SD card in another
computer.

  --preview   draw every screen to the terminal instead of the panel
  --say HEADLINE [LINE...]   draw one screen and exit (must be the last option)
  --no-pil    force the built-in font
  --rotate    flip the picture 180 degrees
"""
import fcntl
import os
import socket
import struct
import subprocess
import sys
import time

W, H = 250, 122            # landscape canvas
PANEL_W, PANEL_H = 122, 250  # the panel's native (portrait) orientation
ROW_BYTES = (PANEL_W + 7) // 8

RST, DC, BUSY, PWR = 17, 25, 24, 18  # BCM numbering; CS is CE0, driven by the kernel

WIFI_WAIT = 90         # seconds to wait for Wi-Fi before drawing "no Wi-Fi"
LATE_WAIT = 15 * 60    # keep watching this long and redraw if Wi-Fi turns up
LOG_PATHS = ["/boot/firmware/show-ip.log", "/tmp/show-ip.log"]


def log(msg):
    line = "%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    sys.stdout.write(line)
    sys.stdout.flush()
    for path in LOG_PATHS:
        try:
            if os.path.exists(path) and os.path.getsize(path) > 200_000:
                os.remove(path)
            with open(path, "a") as f:
                f.write(line)
            return
        except OSError:
            continue


# ---------------------------------------------------------------- network

def run(cmd, timeout=15):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError) as e:
        return "(%s failed: %r)" % (cmd[0], e)


def addresses():
    """Return {interface: ipv4} for every global IPv4 address."""
    found = {}
    for line in run(["ip", "-4", "-o", "addr", "show", "scope", "global"]).splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[2] == "inet":
            found.setdefault(parts[1], parts[3].split("/")[0])
    return found


def wifi_ip(addrs):
    for name, ip in sorted(addrs.items()):
        if name.startswith("wl"):
            return ip
    return None


def wifi_state():
    """One short line saying what the Wi-Fi interface is doing, per NetworkManager."""
    for line in run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device"]).splitlines():
        parts = line.split(":")
        if len(parts) >= 3 and parts[1] == "wifi":
            return "%s: %s" % (parts[0], parts[2])
    return "no Wi-Fi device found"


def log_wifi_details():
    """Record enough to work out why Wi-Fi failed, readable from the SD card."""
    for cmd in (["nmcli", "-t", "device"],
                ["nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "connection", "show"],
                ["nmcli", "-t", "-f", "SSID,CHAN,SIGNAL,SECURITY", "device", "wifi", "list"],
                ["rfkill", "list"]):
        log("$ %s\n%s" % (" ".join(cmd), run(cmd, timeout=30).rstrip()))


# ---------------------------------------------------------------- drawing
# A screen is (title, headline, lines): a small title, an optional big
# headline, and small detail lines that are wrapped to fit.

FONT = {
    "0": "01110 10001 10011 10101 11001 10001 01110",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111",
    "3": "11111 00010 00100 00010 00001 10001 01110",
    "4": "00010 00110 01010 10010 11111 00010 00010",
    "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110",
    "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110",
    "9": "01110 10001 10001 01111 00001 00010 01100",
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010",
    "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    ".": "00000 00000 00000 00000 00000 01100 01100",
    ":": "00000 01100 01100 00000 01100 01100 00000",
    "-": "00000 00000 00000 11111 00000 00000 00000",
    "_": "00000 00000 00000 00000 00000 00000 11111",
    "/": "00001 00001 00010 00100 01000 10000 10000",
    "'": "00100 00100 01000 00000 00000 00000 00000",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


def blank():
    return [bytearray(W) for _ in range(H)]  # 0 = white, 1 = black


def wrap(text, width):
    """Greedy word wrap that also splits words longer than the line."""
    lines, cur = [], ""
    for word in " ".join(str(text).split()).split(" "):
        while len(word) > width:
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:width])
            word = word[width:]
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = (cur + " " + word).strip()
    if cur:
        lines.append(cur)
    return lines


def draw_text(canvas, text, top, scale):
    """Draw one centred line in the built-in 5x7 font."""
    text = "".join(c if c in FONT else " " for c in text.upper())
    left = (W - (6 * len(text) - 1) * scale) // 2
    for i, ch in enumerate(text):
        for r, row in enumerate(FONT[ch].split()):
            for c, bit in enumerate(row):
                if bit == "1":
                    x0, y0 = left + (i * 6 + c) * scale, top + r * scale
                    for y in range(max(0, y0), min(H, y0 + scale)):
                        for x in range(max(0, x0), min(W, x0 + scale)):
                            canvas[y][x] = 1


def render_plain(title, headline, lines):
    canvas = blank()
    draw_text(canvas, title[:20], 6, 2)
    for x in range(10, W - 10):
        canvas[26][x] = 1
    y = 36
    if headline:
        scale = max(1, min(4, (W - 8) // (6 * len(headline))))
        draw_text(canvas, headline, y, scale)
        y += 7 * scale + 12
    for line in [w for l in lines for w in wrap(l, 20)]:
        if y + 14 > H:
            break
        draw_text(canvas, line, y, 2)
        y += 19
    return canvas


def render_pil(title, headline, lines):
    from PIL import Image, ImageDraw, ImageFont

    def font(size, bold=True):
        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        for path in ("/usr/share/fonts/truetype/dejavu/" + name, name):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
        raise OSError("no TrueType font found")

    img = Image.new("1", (W, H), 1)
    d = ImageDraw.Draw(img)

    def width(text, f):
        box = d.textbbox((0, 0), text, font=f)
        return box[2] - box[0]

    def centred(text, y, f):
        box = d.textbbox((0, 0), text, font=f)
        d.text(((W - (box[2] - box[0])) // 2 - box[0], y), text, font=f, fill=0)

    def fitted(text, size, bold):
        while size > 9 and width(text, font(size, bold)) > W - 10:
            size -= 1
        return font(size, bold)

    centred(title, 6, fitted(title, 18, False))
    d.line((10, 32, W - 10, 32), fill=0)
    y = 40
    if headline:
        centred(headline, y + 4, fitted(headline, 36, True))
        y = 94
    small = font(15, False)
    for text in lines:
        words, cur = " ".join(str(text).split()).split(" "), ""
        wrapped = []
        for word in words:
            trial = (cur + " " + word).strip()
            if cur and width(trial, small) > W - 10:
                wrapped.append(cur)
                cur = word
            else:
                cur = trial
        wrapped.append(cur)
        for line in wrapped:
            if y + 16 > H:
                break
            centred(line, y, small)
            y += 19

    px = img.load()
    canvas = blank()
    for yy in range(H):
        row = canvas[yy]
        for xx in range(W):
            if px[xx, yy] == 0:
                row[xx] = 1
    return canvas


USE_PIL = True


def render(title, headline, lines):
    global USE_PIL
    if USE_PIL:
        try:
            return render_pil(title, headline, lines)
        except Exception as e:  # missing Pillow, missing font, anything
            log("Pillow rendering unavailable (%r); using the built-in font" % e)
            USE_PIL = False
    return render_plain(title, headline, lines)


def to_panel(canvas, rotate=False):
    """Turn the landscape canvas into the panel's portrait byte buffer."""
    buf = bytearray([0xFF]) * (ROW_BYTES * PANEL_H)  # 1 bits are white
    for ly in range(H):
        row = canvas[ly]
        for lx in range(W):
            if row[lx]:
                x, y = (W - 1 - lx, H - 1 - ly) if rotate else (lx, ly)
                px, py = y, PANEL_H - 1 - x
                buf[py * ROW_BYTES + px // 8] &= ~(0x80 >> (px % 8)) & 0xFF
    return buf


def preview(canvas):
    for y in range(0, H, 4):
        print("".join(
            "#" if any(canvas[yy][xx] for yy in range(y, min(H, y + 4))
                       for xx in range(x, min(W, x + 2))) else " "
            for x in range(0, W, 2)))


# ---------------------------------------------------------------- hardware

class LgpioPins:
    def __init__(self):
        import lgpio
        self.lg = lgpio
        self.h = lgpio.gpiochip_open(0)
        for pin, level in ((RST, 1), (DC, 0), (PWR, 1)):
            lgpio.gpio_claim_output(self.h, pin, level)
        lgpio.gpio_claim_input(self.h, BUSY)

    def write(self, pin, level):
        self.lg.gpio_write(self.h, pin, level)

    def read(self, pin):
        return self.lg.gpio_read(self.h, pin)

    def close(self):
        self.lg.gpiochip_close(self.h)


class PinctrlPins:
    """Fallback that shells out to the pinctrl tool shipped with Raspberry Pi OS."""

    def __init__(self):
        for pin, level in ((RST, 1), (DC, 0), (PWR, 1)):
            self.write(pin, level)
        subprocess.run(["pinctrl", "set", str(BUSY), "ip"], check=True, timeout=5)

    def write(self, pin, level):
        subprocess.run(["pinctrl", "set", str(pin), "op", "dh" if level else "dl"],
                       check=True, timeout=5)

    def read(self, pin):
        out = subprocess.run(["pinctrl", "get", str(pin)],
                             capture_output=True, text=True, timeout=5).stdout
        return 1 if "| hi" in out else 0

    def close(self):
        pass


def open_pins():
    try:
        pins = LgpioPins()
        log("gpio: using lgpio")
        return pins
    except Exception as e:
        log("gpio: lgpio unavailable (%r); using pinctrl" % e)
        return PinctrlPins()


class Panel:
    """Waveshare 2.13" V4 (SSD1680) full refresh using the panel's built-in waveform."""

    def __init__(self):
        deadline = time.time() + 30   # early in boot the device may not exist yet
        while not os.path.exists("/dev/spidev0.0") and time.time() < deadline:
            time.sleep(0.5)
        self.spi = os.open("/dev/spidev0.0", os.O_WRONLY)
        self.pins = open_pins()
        fcntl.ioctl(self.spi, 0x40016B01, struct.pack("B", 0))        # SPI mode 0
        fcntl.ioctl(self.spi, 0x40046B04, struct.pack("I", 4000000))  # 4 MHz

    def command(self, cmd, data=b""):
        self.pins.write(DC, 0)
        os.write(self.spi, bytes([cmd]))
        if data:
            self.pins.write(DC, 1)
            data = bytes(data)
            for i in range(0, len(data), 2048):
                os.write(self.spi, data[i:i + 2048])

    def wait(self, what, timeout=15):
        start = time.time()
        time.sleep(0.01)
        while self.pins.read(BUSY):
            if time.time() - start > timeout:
                log("panel: still busy %ds after %s; carrying on" % (timeout, what))
                return
            time.sleep(0.05)
        log("panel: %s took %.1fs" % (what, time.time() - start))

    def show(self, buf):
        p = self.pins
        p.write(PWR, 1)
        p.write(RST, 1); time.sleep(0.02)
        p.write(RST, 0); time.sleep(0.002)
        p.write(RST, 1); time.sleep(0.02)
        self.wait("reset")
        self.command(0x12)                      # software reset
        self.wait("software reset")
        self.command(0x01, [0xF9, 0x00, 0x00])  # 250 gate lines
        self.command(0x11, [0x03])              # x and y both increment
        self.command(0x44, [0x00, (PANEL_W - 1) >> 3])
        self.command(0x45, [0x00, 0x00, (PANEL_H - 1) & 0xFF, (PANEL_H - 1) >> 8])
        self.command(0x4E, [0x00])
        self.command(0x4F, [0x00, 0x00])
        self.command(0x3C, [0x05])              # border waveform
        self.command(0x21, [0x00, 0x80])        # display update control
        self.command(0x18, [0x80])              # internal temperature sensor
        self.wait("init")
        self.command(0x24, buf)                 # black/white image RAM
        self.command(0x22, [0xF7])              # full refresh, waveform from the panel
        self.command(0x20)
        self.wait("refresh", timeout=30)
        self.command(0x10, [0x01])              # deep sleep; the image stays put

    def close(self):
        os.close(self.spi)
        self.pins.close()


ROTATE = False


def show(title, headline, lines):
    """Draw a screen. Returns True if the panel accepted it."""
    log("screen: %s | %s | %s" % (title, headline, " / ".join(lines)))
    try:
        panel = Panel()
        try:
            panel.show(to_panel(render(title, headline, lines), ROTATE))
        finally:
            panel.close()
        return True
    except Exception as e:
        log("FAILED to draw: %r" % e)
        return False


# ---------------------------------------------------------------- main

def ip_screen(name, addrs):
    wifi = wifi_ip(addrs)
    others = ["%s %s" % (n, ip) for n, ip in sorted(addrs.items()) if ip != wifi]
    return (name, wifi, others or ["Wi-Fi connected"])


def boot(name):
    show(name, "Starting", ["waiting for Wi-Fi..."])

    deadline = time.time() + WIFI_WAIT
    addrs = addresses()
    while not wifi_ip(addrs) and time.time() < deadline:
        time.sleep(3)
        addrs = addresses()
    log("addresses: %r" % addrs)

    if wifi_ip(addrs):
        show(*ip_screen(name, addrs))
        return

    state = wifi_state()
    log_wifi_details()
    others = ["%s %s" % (n, ip) for n, ip in sorted(addrs.items())]
    show(name, "No Wi-Fi", [state] + (others or ["see show-ip.log on SD card"]))

    deadline = time.time() + LATE_WAIT
    while time.time() < deadline:
        time.sleep(10)
        addrs = addresses()
        if wifi_ip(addrs):
            log("Wi-Fi arrived late: %r" % addrs)
            show(*ip_screen(name, addrs))
            return
    log("gave up waiting for Wi-Fi")


def main(argv):
    global USE_PIL, ROTATE
    USE_PIL = "--no-pil" not in argv
    ROTATE = "--rotate" in argv
    name = socket.gethostname().split(".")[0] + ".local"

    if "--preview" in argv:
        LOG_PATHS.clear()
        demo = {"wlan0": "192.168.100.200", "usb0": "192.168.7.2"}
        for screen in ((name, "Starting", ["waiting for Wi-Fi..."]),
                       ip_screen(name, demo),
                       (name, "No Wi-Fi", ["wlan0: disconnected", "usb0 192.168.7.2"]),
                       (name + " error", None, ["FileNotFoundError: No such file or directory: '/dev/spidev0.0'"])):
            canvas = render(*screen)
            preview(canvas)
            print("-" * (W // 2), "buffer %d bytes" % len(to_panel(canvas, ROTATE)))
        return 0

    if "--say" in argv:
        words = argv[argv.index("--say") + 1:]
        return 0 if show(name, words[0] if words else None, words[1:]) else 1

    log("---- show-ip starting as %s" % name)
    try:
        boot(name)
        return 0
    except Exception as e:
        import traceback
        log("ERROR:\n" + traceback.format_exc())
        show(name + " error", None, ["%s: %s" % (type(e).__name__, e)])
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
