#!/usr/bin/env bash
set -eu
HOST="192.168.200.31"   # e.g. 192.168.200.31
DEST="alpine@$HOST:~/testbed/traffic/"

rsync -av --delete \
  ../traffic/ \
  "$DEST"
ssh alpine@"$HOST" "chmod +x ~/testbed/traffic/*.py"
