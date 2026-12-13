#!/usr/bin/env bash
# Part 3: Odoo 18 Enterprise -> Odoo 18 Community, on a copy of the golden backup.
# Usage: scripts/downgrade_18.sh        (env vars below can be overridden)
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=$PWD

: "${ODOO18:=/opt/odoo/odoo18/odoo}"            # 18.0 Community source
: "${ODOO18_EE:=/opt/odoo/odoo18/enterprise}"   # 18.0 Enterprise source
: "${PY18:=/home/gm/odoo18/bin/python3}"
: "${PGHOST:=localhost}" "${PGUSER:=gm}"
: "${BACKUP:=/opt/odoo/odoo19/backup/northwind}"
: "${FILESTORE:=$HOME/.local/share/Odoo/filestore}"
: "${SRC:=nw18_ee_golden}"                      # golden dump name in $BACKUP
: "${DB:=nw18_down}"
: "${OUT_DB:=nw18_ce}"
export PGHOST PGUSER

CUSTOM=$REPO/northwind_delivery_18
EE_PATH=$ODOO18/addons,$ODOO18_EE,$CUSTOM
CE_PATH=$ODOO18/addons,$CUSTOM
LOGS=$REPO/logs; mkdir -p "$LOGS"
run() { local cmd=$1; shift; "$PY18" "$ODOO18/odoo-bin" "$cmd" --db_host="$PGHOST" --db_user="$PGUSER" --db_password="${PGPASSWORD:-}" -d "$DB" "$@"; }
odoo() { run server "$@"; }
shell() { run shell --no-http --log-level=warn "$@"; }

echo "== 1. restore golden backup as $DB (golden copy is never touched)"
dropdb --if-exists "$DB"
createdb "$DB"
pg_restore --no-owner -d "$DB" "$BACKUP/$SRC.dump"
rm -rf "${FILESTORE:?}/$DB"; mkdir -p "$FILESTORE/$DB"
tar -C "$FILESTORE/$DB" --strip-components=1 -xzf "$BACKUP/${SRC}_filestore.tgz"

echo "== 2. list EE modules"
STEP=list shell --addons-path="$EE_PATH" < scripts/uninstall_ee.py | tee "$LOGS/ee_modules.txt"

echo "== 3. export data that EE uninstall will delete"
EXPORT_DIR=$BACKUP/exports shell --addons-path="$EE_PATH" < scripts/export_ee_data.py | tee "$LOGS/export.txt"

echo "== 4. protect Studio customizations (move them into northwind_custom)"
STEP=protect shell --addons-path="$EE_PATH" < scripts/uninstall_ee.py
STEP=verify_protect shell --addons-path="$EE_PATH" < scripts/uninstall_ee.py | tee "$LOGS/protect.txt"

echo "== 4b. keep business records that EE modules own by xmlid (uninstall would delete them)"
STEP=rescue shell --addons-path="$EE_PATH" < scripts/uninstall_ee.py | tee "$LOGS/rescue.txt"

echo "== 5. uninstall EE modules in order"
for step in apps accounting website studio leftovers web; do
  STEP=$step shell --addons-path="$EE_PATH" < scripts/uninstall_ee.py 2>&1 | tee -a "$LOGS/uninstall.txt"
done

echo "== 6. start on 18 Community only (no EE path) and check"
odoo --addons-path="$CE_PATH" --stop-after-init --no-http --logfile="$LOGS/ce18_start.log" || true
grep -E "ERROR|CRITICAL|WARNING" "$LOGS/ce18_start.log" | grep -v pdfminer || echo "no warnings on CE start"
FIX=${FIX:-0} shell --addons-path="$CE_PATH" < scripts/check_ce.py | tee "$LOGS/check_ce18.txt"

echo "== 7. backup $DB as $OUT_DB"
pg_dump -Fc -f "$BACKUP/$OUT_DB.dump" "$DB"
tar -C "$FILESTORE" --transform "s,^$DB,$OUT_DB," -czf "$BACKUP/${OUT_DB}_filestore.tgz" "$DB"
echo "DOWNGRADE DONE"
