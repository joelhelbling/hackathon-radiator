#!/bin/sh
# Keep a full-screen browser on the radiator's display page, forever.
URL=http://localhost/
PROFILE="$HOME/.config/radiator-kiosk"
mkdir -p "$HOME/.cache"

# Without this, a browser that starts before the server shows an error page and stays there.
until curl -sf -o /dev/null "${URL}healthz"; do sleep 1; done

while true; do
  # If the browser was killed last time, stop it offering to restore the session.
  if [ -f "$PROFILE/Default/Preferences" ]; then
    sed -i 's/"exited_cleanly":false/"exited_cleanly":true/; s/"exit_type":"[^"]*"/"exit_type":"Normal"/' \
      "$PROFILE/Default/Preferences"
  fi
  echo "$(date) starting chromium"
  # --no-memcheck (first, it belongs to Raspberry Pi's launcher script) skips its
  # "not recommended with less than 1GB of RAM" dialog, which would wait for a click.
  chromium --no-memcheck --kiosk "$URL" \
    --user-data-dir="$PROFILE" \
    --ozone-platform=wayland \
    --no-first-run --noerrdialogs --disable-infobars \
    --disable-session-crashed-bubble --hide-crash-restore-bubble \
    --disable-features=Translate --disable-sync --disable-extensions \
    --disable-component-update --disable-background-networking \
    --autoplay-policy=no-user-gesture-required \
    --password-store=basic
  echo "$(date) chromium exited with $?; restarting"
  sleep 2
done
