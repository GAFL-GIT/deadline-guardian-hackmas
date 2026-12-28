#!/usr/bin/env bash
set -euo pipefail
: "${SPRITE_TOKEN:?A scoped Sprites token is required}"
: "${BOX_FOLDER_ID:?Set the dedicated synthetic Box folder ID}"
[[ "$BOX_FOLDER_ID" =~ ^[0-9]+$ ]] || exit 1
org="${FLY_ORG:?Set the authorized Fly organization}"
sprite=deadline-guardian
# A single dedicated Sprite. Do not allocate other resources or enable paid billing.
if ! fly sprites info -o "$org" "$sprite" >/dev/null 2>&1; then
  fly sprites create -o "$org" "$sprite" --max-cpus 1 --max-ram-gb 1 --idle-timeout 30s --no-start --skip-console
fi
# Leave the Sprite stopped if its monthly spend cap cannot be set.
fly sprites spend-limit set -o "$org" -s "$sprite" 0.40
fly sprites config update -o "$org" -s "$sprite" --url-auth sprite
tar --exclude=__pycache__ -czf /tmp/deadline-guardian.tar.gz guardian.py static demo tests
fly sprites file push -o "$org" -s "$sprite" /tmp/deadline-guardian.tar.gz /tmp/deadline-guardian.tar.gz
fly sprites exec -o "$org" -s "$sprite" --timeout 90s -- sh -lc 'mkdir -p /home/sprite/deadline-guardian && tar -xzf /tmp/deadline-guardian.tar.gz -C /home/sprite/deadline-guardian && cd /home/sprite/deadline-guardian && python3 -m unittest discover -s tests -v'
fly sprites exec -o "$org" -s "$sprite" --timeout 90s -- sh -lc "cd /home/sprite/deadline-guardian && python3 guardian.py scan-box --folder '$BOX_FOLDER_ID' --today 2026-12-27 --synthetic-demo --state state.json"
fly sprites exec -o "$org" -s "$sprite" --timeout 30s -- sh -lc 'cd /home/sprite/deadline-guardian && python3 -c "import json; s=json.load(open(\"state.json\")); assert s[\"mode\"]==\"box_demo\" and s[\"scanned_files\"]==3 and not s[\"skipped\"] and s[\"summary\"]==dict(open=10,overdue=1,due_soon=4,needs_review=3); print(\"Verified synthetic Box scan\")"'
fly sprites services register -o "$org" -s "$sprite" http --port 8080 -- python3 /home/sprite/deadline-guardian/guardian.py serve --host 0.0.0.0 --state /home/sprite/deadline-guardian/state.json --port 8080
# Validate the locally served state before allowing public access.
fly sprites exec -o "$org" -s "$sprite" --timeout 30s -- sh -lc 'for i in 1 2 3 4 5; do if curl -fsS http://127.0.0.1:8080/api/state >/tmp/deadline-guardian-health.json; then python3 -c "import json; s=json.load(open(\"/tmp/deadline-guardian-health.json\")); assert s[\"mode\"]==\"box_demo\" and s[\"scanned_files\"]==3"; exit $?; fi; sleep 1; done; exit 1'
fly sprites config update -o "$org" -s "$sprite" --url-auth public
fly sprites url -o "$org" -s "$sprite"
fly sprites spend-limit -o "$org" -s "$sprite"
