#!/bin/sh
# Advertise this Pi on the local network as <hostname>.local, IPv4 only, with
# no lookup delay. Run as root. Safe to run any time; it only acts on a change.
#
# Why this exists. Left alone, avahi advertises every address the Pi has,
# including IPv6 ones that some laptops cannot reach, so their agents failed
# unless forced to IPv4. Advertising IPv4 alone fixes that but makes macOS wait
# 5 seconds on every lookup for an IPv6 answer that never comes. So we publish
# two records ourselves: the IPv4 address, and the same address in IPv4-mapped
# IPv6 form (::ffff:a.b.c.d). The second answers the IPv6 question at once, and
# a client that uses it still talks IPv4 on the wire.
HOSTS=/etc/avahi/hosts
NAME="$(hostname).local"

# The address used to reach the rest of the network.
IP=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1)
[ -n "$IP" ] || IP=$(ip -4 -o addr show scope global | awk '{print $4}' | cut -d/ -f1 | head -1)
[ -n "$IP" ] || exit 0          # no network yet; we are run again when it comes up

WANT="$IP $NAME # radiator
::ffff:$IP $NAME # radiator"
[ "$(grep '# radiator$' $HOSTS 2>/dev/null)" = "$WANT" ] && exit 0

{ grep -v '# radiator$' $HOSTS 2>/dev/null; echo "$WANT"; } > $HOSTS.new && mv $HOSTS.new $HOSTS
systemctl reload-or-restart avahi-daemon
logger -t radiator-name "advertising $NAME as $IP"
