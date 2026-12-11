#!/bin/bash
# Turn this Pi into the radiator appliance. Run as root, on the Pi; safe to re-run.
#   sudo /opt/hackathon-radiator/deploy/setup-pi.sh [--restart-kiosk]
# deploy.sh runs this for you after copying the code over.
set -euo pipefail
APP=/opt/hackathon-radiator
KIOSK_USER=pi
LIGHTDM=/etc/lightdm/lightdm.conf
restart_kiosk=no
[ "${1:-}" = "--restart-kiosk" ] && restart_kiosk=yes

chmod +x $APP/deploy/*.sh $APP/deploy/kiosk/*.sh

# --- the web server
install -m 644 $APP/deploy/hackathon-radiator.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --quiet hackathon-radiator.service
systemctl restart hackathon-radiator.service
echo "server: restarted"

# --- the name: zero.local must resolve to IPv4 only
# The Pi picks up IPv6 addresses from the network and would advertise those too.
# Many clients try IPv6 first, and on some laptops those addresses are not
# reachable, so `curl http://zero.local/...` failed unless forced with -4.
AVAHI=/etc/avahi/avahi-daemon.conf
[ -f $AVAHI.before-radiator ] || cp $AVAHI $AVAHI.before-radiator
before=$(md5sum < $AVAHI)
sed -i -E 's/^#?use-ipv6=.*/use-ipv6=no/; s/^#?publish-aaaa-on-ipv4=.*/publish-aaaa-on-ipv4=no/' $AVAHI
if [ "$before" != "$(md5sum < $AVAHI)" ]; then
  systemctl restart avahi-daemon
  echo "name: now advertising IPv4 only (original saved as $AVAHI.before-radiator)"
else
  echo "name: already IPv4 only"
fi

# --- the kiosk: log in automatically, straight into our session
install -m 644 $APP/deploy/kiosk/radiator-kiosk.desktop /usr/share/wayland-sessions/
[ -f $LIGHTDM.before-radiator ] || cp $LIGHTDM $LIGHTDM.before-radiator
before=$(md5sum < $LIGHTDM)
sed -i -E "s/^#?autologin-user=.*/autologin-user=$KIOSK_USER/; s/^#?autologin-session=.*/autologin-session=radiator-kiosk/" $LIGHTDM
grep -q "^autologin-user=" $LIGHTDM    || sed -i "/^\[Seat:\*\]/a autologin-user=$KIOSK_USER" $LIGHTDM
grep -q "^autologin-session=" $LIGHTDM || sed -i "/^\[Seat:\*\]/a autologin-session=radiator-kiosk" $LIGHTDM
systemctl --quiet set-default graphical.target
if [ "$before" != "$(md5sum < $LIGHTDM)" ]; then
  echo "kiosk: auto-login configured (original saved as $LIGHTDM.before-radiator)"
  restart_kiosk=yes
fi
if [ $restart_kiosk = yes ]; then
  systemctl restart lightdm
  echo "kiosk: display manager restarted"
else
  echo "kiosk: unchanged (the display page reloads itself when the server restarts)"
fi
