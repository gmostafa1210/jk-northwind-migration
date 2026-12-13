#!/usr/bin/env bash
# Part 4: Odoo 18 Community -> Odoo 19 Community with OpenUpgrade, on a copy of the nw18_ce backup.
# Usage: scripts/upgrade_19.sh        (env vars below can be overridden)
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=$PWD

: "${ODOO19:=/opt/odoo/odoo19/odoo}"            # 19.0 Community source
: "${OPENUPGRADE:=/opt/odoo/odoo19/OpenUpgrade}" # OCA/OpenUpgrade, branch 19.0
: "${PY19:=/home/gm/odoo19/bin/python3}"        # venv with openupgradelib
: "${ODOO18:=/opt/odoo/odoo18/odoo}"            # 18.0 sources: only read for their demo file lists
: "${ODOO18_EE:=/opt/odoo/odoo18/enterprise}"
: "${PGHOST:=localhost}" "${PGUSER:=gm}"
: "${BACKUP:=/opt/odoo/odoo19/backup/northwind}"
: "${FILESTORE:=$HOME/.local/share/Odoo/filestore}"
: "${SRC:=nw18_ce}"
: "${DB:=nw19_ce}"
export PGHOST PGUSER

CUSTOM=$REPO/northwind_delivery_19
UPGRADE_PATH=$ODOO19/addons,$OPENUPGRADE,$CUSTOM
CE_PATH=$ODOO19/addons,$CUSTOM
LOGS=$REPO/logs; mkdir -p "$LOGS"
run() { local cmd=$1; shift; "$PY19" "$ODOO19/odoo-bin" "$cmd" --db_host="$PGHOST" --db_user="$PGUSER" --db_password="${PGPASSWORD:-}" -d "$DB" "$@"; }

echo "== 1. restore $SRC as $DB"
dropdb --if-exists "$DB"
createdb "$DB"
pg_restore --no-owner -d "$DB" "$BACKUP/$SRC.dump"
rm -rf "${FILESTORE:?}/$DB"; mkdir -p "$FILESTORE/$DB"
tar -C "$FILESTORE/$DB" --strip-components=1 -xzf "$BACKUP/${SRC}_filestore.tgz"

echo "== 2. OpenUpgrade coverage of the installed modules"
"$PY19" scripts/openupgrade_coverage.py "$DB" "$OPENUPGRADE/docsource/modules180-190.rst" | tee "$LOGS/coverage.txt"

echo "== 2b. pre-upgrade fixes (leftover module rows, demo xmlids)"
"$PY19" scripts/pre_upgrade_19.py "$DB" "$ODOO19/addons,$ODOO19/odoo/addons,$OPENUPGRADE,$CUSTOM" \
  "$ODOO18/addons,$ODOO18/odoo/addons,$ODOO18_EE" | tee "$LOGS/pre_upgrade.txt"

echo "== 3. OpenUpgrade run (-u all)"
start=$(date +%s)
run server --addons-path="$UPGRADE_PATH" \
  --upgrade-path="$OPENUPGRADE/openupgrade_scripts/scripts" \
  --load=base,web,openupgrade_framework \
  -u all --stop-after-init --no-http --logfile="$LOGS/upgrade.log"
echo "upgrade took $(( $(date +%s) - start ))s"
grep -E " (ERROR|CRITICAL) " "$LOGS/upgrade.log" | head -50 || echo "no ERROR/CRITICAL in upgrade.log"

echo "== 4. start normally on 19 CE (no openupgrade_framework) and check"
run server --addons-path="$CE_PATH" --stop-after-init --no-http --logfile="$LOGS/ce19_start.log"
grep -E " (ERROR|CRITICAL|WARNING) " "$LOGS/ce19_start.log" || echo "no warnings on 19 start"
FIX=${FIX:-0} run shell --addons-path="$CE_PATH" --no-http --log-level=warn < scripts/check_ce.py | tee "$LOGS/check_ce19.txt"

echo "== 5. backup $DB"
pg_dump -Fc -f "$BACKUP/$DB.dump" "$DB"
tar -C "$FILESTORE" -czf "$BACKUP/${DB}_filestore.tgz" "$DB"
echo "UPGRADE DONE"
