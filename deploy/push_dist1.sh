#!/usr/bin/env bash
set -eu
HOST="192.168.200.21"   # e.g. 192.168.200.11
DEST="root@$HOST:~/testbed/qos/"

rsync -av --delete \
  ../qos/ \
  "$DEST"
ssh root@"$HOST" "chmod +x ~/testbed/qos/*.py"
