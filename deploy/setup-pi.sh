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

# --- the name: zero.local resolves to IPv4, instantly (see publish-name.sh for why)
AVAHI=/etc/avahi/avahi-daemon.conf
[ -f $AVAHI.before-radiator ] || cp $AVAHI $AVAHI.before-radiator
before=$(md5sum < $AVAHI)
# avahi publishes nothing about its own addresses; publish-name.sh supplies the two records.
sed -i -E 's/^#?use-ipv6=.*/use-ipv6=no/; s/^#?publish-aaaa-on-ipv4=.*/publish-aaaa-on-ipv4=yes/; s/^#?publish-addresses=.*/publish-addresses=no/' $AVAHI
install -m 755 $APP/deploy/50-radiator-name /etc/NetworkManager/dispatcher.d/50-radiator-name
if [ "$before" != "$(md5sum < $AVAHI)" ]; then
  systemctl restart avahi-daemon
  echo "name: avahi reconfigured (original saved as $AVAHI.before-radiator)"
fi
$APP/deploy/publish-name.sh
echo "name: $(grep -c '# radiator$' /etc/avahi/hosts) address records published for $(hostname).local"

# --- no USB gadget network
# The Pi was first set up with USB networking (usb0, 192.168.7.x). That range
# can overlap the venue Wi-Fi's, and then the Pi answers some Wi-Fi laptops down
# the USB cable instead, so they cannot reach it. SSH over Wi-Fi replaced it.
CMDLINE=/boot/firmware/cmdline.txt
if grep -q "g_ether" $CMDLINE; then
  [ -f $CMDLINE.before-radiator ] || cp $CMDLINE $CMDLINE.before-radiator
  sed -i -E 's/ modules-load=dwc2,g_ether//' $CMDLINE
  echo "usb network: will no longer load at boot (original saved as $CMDLINE.before-radiator)"
fi
if [ -e /sys/class/net/usb0 ]; then
  modprobe -r g_ether && echo "usb network: switched off"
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
