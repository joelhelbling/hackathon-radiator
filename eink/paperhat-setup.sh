#!/bin/bash
# One-shot installer, run by systemd straight from the kernel command line
# (systemd.run=... in cmdline.txt). It installs the e-paper IP display and the
# Wi-Fi settings from the SD card's boot partition, then the Pi reboots into a
# normal boot. Everything it does is logged to paperhat-setup.log on the boot
# partition, readable from any computer.
BOOT=/boot/firmware
SRC=$BOOT/paperhat
exec >>"$BOOT/paperhat-setup.log" 2>&1
echo "==== paperhat-setup starting: $(date)"

# 1. Take ourselves off the command line first, so this can never loop.
sed -i -E 's/ systemd\.run=[^ ]*//; s/ systemd\.run_(success|failure)_action=[^ ]*//g; s/ systemd\.unit=kernel-command-line\.target//' $BOOT/cmdline.txt
sync
echo "cmdline now: $(cat $BOOT/cmdline.txt)"
mount -o remount,rw / 2>&1

say() { python3 $SRC/show-ip.py --say "$@"; echo "screen '$1' exit code: $?"; }

# 2. Sign of life.
say "Installing" "one moment..."

# 3. The display script and its boot service.
install -m 755 $SRC/show-ip.py /usr/local/bin/show-ip.py && echo "installed show-ip.py"
install -m 644 $SRC/show-ip.service /etc/systemd/system/show-ip.service && echo "installed show-ip.service"
systemctl daemon-reload
systemctl enable show-ip.service; echo "enable exit code: $?"

# 4. Wi-Fi from network-config.
rfkill unblock wifi 2>&1
python3 $SRC/wifi-from-network-config.py; WIFI=$?
echo "wifi setup exit code: $WIFI"

# 5. Diagnostics, so we can see why the earlier attempts did nothing.
D=$SRC/diag; mkdir -p $D
{
  echo "## model";       tr -d '\0' </proc/device-tree/model; echo
  echo "## os";          cat /etc/os-release
  echo "## kernel";      uname -a
  echo "## spi";         ls -la /dev/spidev* 2>&1
  echo "## python";      python3 -c 'import sys; print(sys.version)'
  for m in PIL lgpio yaml spidev gpiozero; do
    python3 -c "import $m; print('$m ok', getattr($m, '__version__', ''))" 2>&1 | tail -1
  done
  echo "## pinctrl";     pinctrl get 17,18,24,25,8,10,11 2>&1
  echo "## epaper pkgs"; dpkg -l 2>/dev/null | grep -iE "epd|waveshare|inky|papirus" ; pip list 2>/dev/null | grep -iE "epd|waveshare|inky"
  echo "## services";    systemctl list-unit-files 2>&1 | grep -iE "cloud|show-ip|epd|paper|NetworkManager|netplan"
  echo "## nm connection files"; ls -la /etc/NetworkManager/system-connections/ /run/NetworkManager/system-connections/ 2>&1
  echo "## netplan";     ls -la /etc/netplan/ 2>&1
  echo "## rfkill";      rfkill list 2>&1
  echo "## boots";       journalctl --list-boots --no-pager 2>&1 | tail -15
} >$D/system.txt 2>&1
{
  echo "## cloud-init status"; cloud-init status --long 2>&1
  echo "## /var/lib/cloud";    ls -la /var/lib/cloud/ /var/lib/cloud/instances/ 2>&1; cat /var/lib/cloud/data/instance-id 2>&1
  echo "## cloud cfg";         ls -la /etc/cloud/ /etc/cloud/cloud.cfg.d/ 2>&1
  echo "## cloud-init.log (tail)"; tail -n 150 /var/log/cloud-init.log 2>&1
  echo "## cloud-init-output.log (tail)"; tail -n 60 /var/log/cloud-init-output.log 2>&1
} >$D/cloud-init.txt 2>&1
journalctl -b -1 --no-pager -p warning 2>&1 | tail -n 200 >$D/previous-boot-warnings.txt
echo "diagnostics written to $D"

# 6. Report, then reboot into a normal boot (systemd.run_success_action=reboot).
if [ "$WIFI" = 0 ]; then say "Installed" "rebooting..."; else say "Wi-Fi setup failed" "see paperhat-setup.log"; fi
echo "==== paperhat-setup finished: $(date)"
sync
exit 0
