#!/usr/bin/env python3
"""Turn the Wi-Fi entries in /boot/firmware/network-config into NetworkManager
connections, so Wi-Fi settings edited on the SD card take effect without
relying on cloud-init. Prints network names only, never passwords."""
import os
import sys

import yaml

SRC = sys.argv[1] if len(sys.argv) > 1 else "/boot/firmware/network-config"
DEST = sys.argv[2] if len(sys.argv) > 2 else "/etc/NetworkManager/system-connections"

cfg = yaml.safe_load(open(SRC)) or {}
wifis = (cfg.get("network") or {}).get("wifis") or {}
count = 0
for iface, settings in wifis.items():
    for ssid, ap in ((settings or {}).get("access-points") or {}).items():
        password = (ap or {}).get("password")
        count += 1
        lines = ["[connection]", "id=paperhat-wifi-%d" % count, "type=wifi",
                 "interface-name=%s" % iface, "autoconnect=true", "autoconnect-priority=10", "",
                 "[wifi]", "mode=infrastructure", "ssid=%s" % ssid, ""]
        if password:
            lines += ["[wifi-security]", "key-mgmt=wpa-psk", "psk=%s" % password, ""]
        lines += ["[ipv4]", "method=auto", "", "[ipv6]", "method=auto", ""]
        path = os.path.join(DEST, "paperhat-wifi-%d.nmconnection" % count)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(lines))
        os.chmod(path, 0o600)
        print("wrote %s for network %r on %s (%s)" % (
            path, ssid, iface, "with password" if password else "open network"))
if not count:
    print("no Wi-Fi networks found in %s" % SRC)
    sys.exit(1)
