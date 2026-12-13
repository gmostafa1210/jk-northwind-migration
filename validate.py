#!/usr/bin/env python3
"""Compare a source Odoo database with the migrated one over XML-RPC.

    python3 validate.py                                  # 18 CE :8069 nw18_ce  vs  19 CE :8070 nw19_ce
    python3 validate.py --src http://localhost:8069 --src-db odoo-18-jk --dst-db odoo-19-jk ...

Prints one table of checks (counts, posted totals per year, trial balance, stock, Studio
fields, delivery zones) and exits 1 when a difference is found that is not in EXPECTED.
Only search_count / search_read are used, so it works the same on 18 and 19
(read_group changed its API in 19).
"""
import argparse
import sys
import xmlrpc.client
from collections import defaultdict

# Differences that the migration causes on purpose (Enterprise apps removed).
EXPECTED = {
    "helpdesk.ticket": "Helpdesk is Enterprise; tickets exported to CSV/JSON before uninstall",
    "sign.request": "Sign is Enterprise; signed PDFs exported before uninstall",
    "documents.document": "Documents is Enterprise; files exported with folder paths before uninstall",
}


class Odoo:
    def __init__(self, url, db, user, password):
        self.db, self.password = db, password
        self.uid = xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/common").authenticate(db, user, password, {})
        if not self.uid:
            sys.exit(f"login failed on {url} / {db}")
        self.obj = xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/object", allow_none=True)
        self.models = set(r["model"] for r in self.call("ir.model", "search_read", [], fields=["model"]))

    def call(self, model, method, *args, **kw):
        kw.setdefault("context", {"active_test": False})
        return self.obj.execute_kw(self.db, self.uid, self.password, model, method, list(args), kw)

    def count(self, model, domain=()):
        return self.call(model, "search_count", list(domain)) if model in self.models else None

    def read(self, model, domain, fields):
        if model not in self.models:
            return None
        return self.call(model, "search_read", list(domain), fields=fields, order="id")


def m2o(v):
    return v[0] if v else False


def checks(o):
    """Return {check name: value} for one database. Value None = model not present."""
    r = {}
    for model in ["res.partner", "product.product", "sale.order", "sale.order.line", "purchase.order",
                  "purchase.order.line", "account.move.line", "account.bank.statement.line",
                  "account.payment", "stock.picking", "stock.move", "stock.quant", "crm.lead",
                  "delivery.zone", "helpdesk.ticket", "sign.request", "documents.document"]:
        r[f"count {model}"] = o.count(model)
    for mt in ["entry", "out_invoice", "out_refund", "in_invoice", "in_refund", "out_receipt", "in_receipt"]:
        r[f"count account.move {mt}"] = o.count("account.move", [("move_type", "=", mt)])
    r["count bank lines reconciled"] = o.count("account.bank.statement.line", [("is_reconciled", "=", True)])

    # posted invoice totals per year and type
    moves = o.read("account.move", [("state", "=", "posted"), ("move_type", "!=", "entry")],
                   ["move_type", "invoice_date", "amount_total_signed", "amount_residual_signed", "payment_state"])
    tot = defaultdict(float)
    for m in moves:
        key = f"{(m['invoice_date'] or '????')[:4]} {m['move_type']}"
        tot[f"posted total {key}"] += m["amount_total_signed"]
        tot[f"posted residual {key}"] += m["amount_residual_signed"]
        tot[f"payment_state {m['move_type']} {m['payment_state']}"] += 1
    r.update({k: round(v, 2) for k, v in tot.items()})

    # trial balance: balance per account over all posted lines
    # shortcut: one search_read of all lines, fine for ~1M lines; page it for bigger databases
    tb = defaultdict(float)
    for line in o.read("account.move.line", [("parent_state", "=", "posted")], ["account_id", "balance"]):
        tb[m2o(line["account_id"])] += line["balance"]
    r.update({f"balance account id {k}": round(v, 2) for k, v in tb.items() if round(v, 2)})

    # stock on hand per product and location
    sq = defaultdict(float)
    for q in o.read("stock.quant", [("location_id.usage", "=", "internal")], ["product_id", "location_id", "quantity"]):
        sq[(m2o(q["product_id"]), m2o(q["location_id"]))] += q["quantity"]
    r.update({f"stock product {p} loc {l}": round(v, 4) for (p, l), v in sq.items()})

    # Studio fields and delivery zones keep their values (per record)
    for model, fields in [("sale.order", ["x_studio_customer_po", "x_studio_rush_order", "delivery_zone_id"]),
                          ("res.partner", ["x_studio_loyalty_tier", "x_studio_customer_since"])]:
        for f in fields:
            try:
                rows = o.read(model, [(f, "!=", False)], [f])
            except xmlrpc.client.Fault:
                r[f"field {model}.{f}"] = None  # field missing
                continue
            r[f"field {model}.{f} filled"] = len(rows)
            r[f"field {model}.{f} values"] = hash(tuple((x["id"], str(m2o(x[f]) if isinstance(x[f], list) else x[f])) for x in rows))
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--src", default="http://localhost:8069")
    p.add_argument("--src-db", default="nw18_ce")
    p.add_argument("--dst", default="http://localhost:8070")
    p.add_argument("--dst-db", default="nw19_ce")
    p.add_argument("--user", default="admin")
    p.add_argument("--password", default="admin")
    p.add_argument("--all", action="store_true", help="print matching rows too")
    a = p.parse_args()

    src = checks(Odoo(a.src, a.src_db, a.user, a.password))
    dst = checks(Odoo(a.dst, a.dst_db, a.user, a.password))

    bad = expected = ok = 0
    print(f"{'check':58} {'source':>14} {'target':>14}  result")
    print("-" * 100)
    for key in sorted(set(src) | set(dst)):
        s, d = src.get(key), dst.get(key)
        if s == d:
            ok += 1
            if not a.all:
                continue
            res = "ok"
        elif any(m in key for m in EXPECTED):
            expected += 1
            res = "EXPECTED: " + next(v for m, v in EXPECTED.items() if m in key)
        else:
            bad += 1
            res = "MISMATCH"
        show = lambda v: "n/a" if v is None else ("<hash>" if key.endswith(" values") else v)  # noqa: E731
        print(f"{key:58} {show(s)!s:>14} {show(d)!s:>14}  {res}")
    print("-" * 100)
    print(f"{ok} equal, {expected} expected differences, {bad} mismatches")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
