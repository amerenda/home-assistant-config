#!/bin/sh
# Builds a throwaway /config shaped like the HA pod after git-sync, then runs check_config.
# Usage (inside the HA image): sh ci/check.sh
set -eu
REPO=$(cd "$(dirname "$0")/.." && pwd)
CFG=$(mktemp -d)
mkdir -p "$CFG/git"
# media_dirs in configuration.yaml are absolute /config/www paths
mkdir -p /config/www/pets /config/www/intruders
ln -s "$REPO" "$CFG/git/current"
cp "$REPO/configuration.yaml" "$CFG/configuration.yaml"
ln -s "$REPO/python_scripts" "$CFG/python_scripts"
ln -s "$REPO/blueprints" "$CFG/blueprints"
echo '[]' > "$CFG/automations.yaml"
echo '[]' > "$CFG/scenes.yaml"
echo '{}' > "$CFG/scripts.yaml"
export HA_DB_URL="sqlite:///$CFG/ci.db" JELLYFIN_API_KEY=ci
OUT=$(mktemp)
RC=0
python3 -m homeassistant --script check_config --config "$CFG" >"$OUT" 2>&1 || RC=$?
cat "$OUT"
[ "$RC" -eq 0 ] || exit "$RC"
# HA keeps the last value of a duplicate key and logs a warning at each load.
# YAML merge keys (<<:) with overrides cause this. Use scalar anchors instead.
if grep -q 'contains duplicate key' "$OUT"; then
  echo "FAIL: duplicate YAML keys (see the warnings above)" >&2
  exit 1
fi
# WO-0542: mqtt.publish is admin-only, and scripts and template entity actions
# run as the calling user. They fire event sl_mqtt_publish; automation
# sl_mqtt_relay publishes. Exception: set_bulb_defaults (admin maintenance).
if grep -rnE '(action|service): *mqtt\.publish' "$REPO/scripts" "$REPO/packages" | grep -v '/scripts/set_bulb_defaults.yaml:'; then
  echo "FAIL: mqtt.publish in a script or package (non-admin users get Unauthorized). Use event sl_mqtt_publish (WO-0542)." >&2
  exit 1
fi
# WO-0673: the health checks of Uni and the story on Dean, on a real Home Assistant (about 1 min)
python3 "$REPO/ci/tests/uni_story.py" "$(mktemp -d)"
# WO-0675: the camera modes away, listen and private, with simulated cameras (about 3 min)
python3 "$REPO/ci/tests/camera_listen.py" "$(mktemp -d)"
