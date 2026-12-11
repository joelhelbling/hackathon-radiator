"""Settings, all overridable with RADIATOR_* environment variables."""
import os
from dataclasses import dataclass


def _env(name, default, cast=str):
    value = os.environ.get("RADIATOR_" + name)
    return default if value is None or value == "" else cast(value)


@dataclass
class Config:
    data_dir: str = "data"
    public_url: str = "http://zero.local"   # what we tell people to type
    host: str = "::"                        # dual-stack: IPv4 and IPv6
    port: int = 80
    slide_seconds: float = 15.0
    half_life_minutes: float = 20.0         # an artifact's odds halve this often
    weight_floor: float = 0.05              # ...but never drop below this
    welcome_weight: float = 0.1             # the built-in slide's fixed odds
    cooldown_seconds: float = 120.0         # one post per IP per this long
    max_html_bytes: int = 2 * 1024 * 1024
    max_image_bytes: int = 8 * 1024 * 1024
    default_display: str = "1280x800"       # until the projector reports its size

    @classmethod
    def from_env(cls):
        d = cls()
        return cls(
            data_dir=_env("DATA_DIR", d.data_dir),
            public_url=_env("PUBLIC_URL", d.public_url).rstrip("/"),
            host=_env("HOST", d.host),
            port=_env("PORT", d.port, int),
            slide_seconds=_env("SLIDE_SECONDS", d.slide_seconds, float),
            half_life_minutes=_env("HALF_LIFE_MINUTES", d.half_life_minutes, float),
            weight_floor=_env("WEIGHT_FLOOR", d.weight_floor, float),
            welcome_weight=_env("WELCOME_WEIGHT", d.welcome_weight, float),
            cooldown_seconds=_env("COOLDOWN_SECONDS", d.cooldown_seconds, float),
            max_html_bytes=_env("MAX_HTML_BYTES", d.max_html_bytes, int),
            max_image_bytes=_env("MAX_IMAGE_BYTES", d.max_image_bytes, int),
            default_display=_env("DEFAULT_DISPLAY", d.default_display),
        )
