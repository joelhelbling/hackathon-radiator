#!/bin/sh
# The kiosk's login session: labwc with nothing but our browser loop.
# Mirrors /usr/bin/labwc-pi, minus the desktop (panel, file manager), to save memory.
[ -r /usr/bin/setup_env ] && . /usr/bin/setup_env
if raspi-config nonint is_pi && ! raspi-config nonint gpu_has_mmu; then
  export WLR_RENDERER=pixman
fi
exec /usr/bin/labwc -C /opt/hackathon-radiator/deploy/kiosk/labwc
