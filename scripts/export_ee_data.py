# Export what is lost when the Enterprise apps are uninstalled.
# Run on the 18 EE database (a copy is fine) BEFORE any uninstall:
#   EXPORT_DIR=/path/to/exports odoo-bin shell -d nw18_down --addons-path=<18 CE>,<18 EE>,<custom> --no-http < scripts/export_ee_data.py
# Writes CSV/JSON/XML/XLSX files plus the binary files of tickets, signed documents and Documents.
import csv
import json
import os
import re
from pathlib import Path

env = env  # noqa: F821  (provided by odoo shell)
out = Path(os.environ.get("EXPORT_DIR", "exports"))
out.mkdir(parents=True, exist_ok=True)


def safe(name):
    return re.sub(r"[^\w.\- ]+", "_", name or "unnamed").strip()[:120]


def write_attachment(att, folder):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / safe(f"{att.id}_{att.name}")
    if att.type == "binary" and att.raw:
        path.write_bytes(att.raw)
    elif att.type == "url":
        path.with_suffix(".url.txt").write_text(att.url or "")
    return str(path.relative_to(out))


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


counts = {}

# 1. Helpdesk tickets, their chatter and attachments (target: OCA helpdesk_mgmt)
if "helpdesk.ticket" in env:
    tickets = env["helpdesk.ticket"].with_context(active_test=False).search([], order="id")
    rows, messages = [], []
    for t in tickets:
        rows.append({
            "id": t.id, "ref": t.ticket_ref, "name": t.name, "team": t.team_id.name,
            "stage": t.stage_id.name, "partner": t.partner_id.display_name, "partner_email": t.partner_email,
            "user": t.user_id.name, "priority": t.priority, "tags": ",".join(t.tag_ids.mapped("name")),
            "create_date": t.create_date, "close_date": t.close_date, "description": t.description or "",
        })
        for m in t.message_ids.sorted("id"):
            messages.append({"ticket_id": t.id, "date": str(m.date), "author": m.author_id.display_name,
                             "type": m.message_type, "subtype": m.subtype_id.name, "body": m.body or "",
                             "attachments": [write_attachment(a, out / "helpdesk" / str(t.id)) for a in m.attachment_ids]})
    write_csv(out / "helpdesk_tickets.csv", rows)
    (out / "helpdesk_messages.json").write_text(json.dumps(messages, indent=1, default=str))
    counts["helpdesk_tickets"] = len(rows)
    counts["helpdesk_messages"] = len(messages)

# 2. Sign requests and their signed PDFs
if "sign.request" in env:
    rows = []
    for r in env["sign.request"].with_context(active_test=False).search([], order="id"):
        files = [write_attachment(a, out / "sign" / str(r.id)) for a in r.completed_document_attachment_ids]
        rows.append({"id": r.id, "reference": r.reference, "state": r.state, "template": r.template_id.name,
                     "signers": ", ".join(r.request_item_ids.mapped("partner_id.display_name")),
                     "create_date": r.create_date, "completed_files": ";".join(files)})
    write_csv(out / "sign_requests.csv", rows)
    counts["sign_requests"] = len(rows)

# 3. Documents: files with their folder path
if "documents.document" in env:
    rows = []
    for d in env["documents.document"].with_context(active_test=False).search([("type", "!=", "folder")], order="id"):
        folder_path = []
        f = d.folder_id
        while f:
            folder_path.insert(0, safe(f.name))
            f = f.folder_id
        file = write_attachment(d.attachment_id, out / "documents" / Path(*folder_path)) if d.attachment_id else ""
        rows.append({"id": d.id, "name": d.name, "folder": "/".join(folder_path), "type": d.type,
                     "url": d.url or "", "owner": d.owner_id.name, "partner": d.partner_id.display_name,
                     "res_model": d.res_model or "", "res_id": d.res_id or "",
                     "tags": ",".join(d.tag_ids.mapped("name")), "file": file})
    write_csv(out / "documents.csv", rows)
    counts["documents"] = len(rows)

# 4. Studio customizations: field definitions and view arch
studio = env["ir.model.data"].search([("module", "=", "studio_customization")])
fields_def, views = [], []
for xmlid in studio:
    rec = env[xmlid.model].browse(xmlid.res_id).exists()
    if not rec:
        continue
    if xmlid.model == "ir.model.fields":
        fields_def.append({"xmlid": xmlid.complete_name, "model": rec.model, "name": rec.name, "ttype": rec.ttype,
                           "label": rec.field_description, "relation": rec.relation,
                           "selection": [(s.value, s.name) for s in rec.selection_ids]})
    elif xmlid.model == "ir.ui.view":
        views.append(rec)
        (out / "studio").mkdir(exist_ok=True)
        (out / "studio" / f"{safe(xmlid.name)}.xml").write_text(
            f"<!-- {rec.name} | model {rec.model} | inherits {rec.inherit_id.xml_id} -->\n{rec.arch_db}\n")
(out / "studio_fields.json").write_text(json.dumps(fields_def, indent=1))
counts["studio_fields"] = len(fields_def)
counts["studio_views"] = len(views)

# 5. Financial reports per year (EE account_reports), as XLSX
reports = {
    "profit_and_loss": "account_reports.profit_and_loss",
    "balance_sheet": "account_reports.balance_sheet",
    "aged_receivable": "account_reports.aged_receivable_report",
    "aged_payable": "account_reports.aged_payable_report",
    "general_ledger": "account_reports.general_ledger_report",
    "trial_balance": "account_reports.trial_balance_report",
}
(out / "reports").mkdir(exist_ok=True)
n = 0
for year in (2024, 2025, 2026):
    for label, xmlid in reports.items():
        report = env.ref(xmlid, raise_if_not_found=False)
        if not report:
            continue
        options = report.get_options({"date": {"date_from": f"{year}-01-01", "date_to": f"{year}-12-31",
                                               "mode": "range", "filter": "custom"},
                                      "unfold_all": True})
        res = report.export_to_xlsx(options)
        (out / "reports" / f"{year}_{label}.xlsx").write_bytes(res["file_content"])
        n += 1
counts["report_files"] = n

# 6. Bank reconciliation state (CE keeps the links, this is the proof to compare after)
rows = []
for st in env["account.bank.statement.line"].search([], order="id"):
    rows.append({"id": st.id, "date": st.date, "journal": st.journal_id.name, "ref": st.payment_ref,
                 "partner": st.partner_id.display_name, "amount": st.amount, "is_reconciled": st.is_reconciled,
                 "matched": ";".join(st.move_id.line_ids.matched_debit_ids.debit_move_id.move_id.mapped("name")
                                     + st.move_id.line_ids.matched_credit_ids.credit_move_id.move_id.mapped("name"))})
write_csv(out / "bank_statement_lines.csv", rows)
counts["bank_statement_lines"] = len(rows)

(out / "export_summary.json").write_text(json.dumps(counts, indent=1))
print("EXPORT OK", json.dumps(counts))
