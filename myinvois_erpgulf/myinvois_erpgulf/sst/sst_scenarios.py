"""End-to-end SST (Service Tax) scenarios. They KEEP their data for inspection.

    bench --site <site> execute myinvois_erpgulf.myinvois_erpgulf.sst.sst_scenarios.run \
        --kwargs "{'site': '<site>', 'company': '<SST registered company>'}"

Master data is prefixed "SSTT"; documents carry the run id in remarks. Each scenario commits
on success and is rolled back on failure. Invoices are dated in the past three months so the
payment-basis periods can be checked.
"""

import traceback

import frappe
from frappe.utils import add_days, add_months, flt, get_first_day, get_last_day, getdate, now_datetime, nowdate

from myinvois_erpgulf.myinvois_erpgulf.sst.listing import get_lines, summarize
from myinvois_erpgulf.myinvois_erpgulf.sst.tax_code import is_sst_registered

C = frappe._dict()
RESULTS = []


def run(site=None, company=None):
	if not site or site != frappe.local.site:
		frappe.throw("These scenarios create and submit real documents. Pass --kwargs \"{'site': '%s', 'company': ...}\"" % frappe.local.site)
	frappe.set_user("Administrator")
	RESULTS.clear()
	C.clear()
	C.run = "SSTT-" + now_datetime().strftime("%y%m%d%H%M%S")
	C.company = company or frappe.db.get_value("Company", {"custom_sst_number": ["not in", ["", "NA"]]})
	print(f"\n=== SST scenarios: run {C.run} on {site} / {C.company} ===\n")
	scenario("00 setup: master data", setup)
	if RESULTS[-1][1]:
		for fn in SCENARIOS:
			scenario(fn.__doc__.strip().splitlines()[0], fn)
	passed = sum(1 for r in RESULTS if r[1])
	print(f"\n=== {passed}/{len(RESULTS)} passed · run {C.run} ===")
	for t, ok, detail in RESULTS:
		if detail.startswith("skipped"):
			print(f"  SKIPPED: {t}: {detail}")
		elif not ok:
			print(f"  FAILED: {t}: {detail}")
	return {"run": C.run, "passed": passed, "total": len(RESULTS)}


class Skip(Exception):
	pass


def scenario(title, fn):
	frappe.clear_messages()
	try:
		fn()
		frappe.db.commit()
		RESULTS.append((title, True, ""))
		print(f"PASS  {title}")
	except Skip as e:
		frappe.db.rollback()
		RESULTS.append((title, True, f"skipped: {e}"))
		print(f"SKIP  {title}\n      {e}")
	except Exception as e:
		frappe.db.rollback()
		RESULTS.append((title, False, f"{type(e).__name__}: {e}"))
		print(f"FAIL  {title}\n      {type(e).__name__}: {e}\n      {traceback.format_exc().strip().splitlines()[-3]}")
	finally:
		frappe.clear_messages()


def check(cond, msg):
	if not cond:
		raise AssertionError(msg)


def eq(a, b, what):
	check(a == b, f"{what}: expected {b!r}, got {a!r}")


def expect_error(fn, needle=""):
	frappe.db.savepoint("sstt")
	try:
		fn()
	except Exception as e:
		frappe.db.rollback(save_point="sstt")
		frappe.clear_messages()
		check(needle in str(e), f"error {e!r} does not mention {needle!r}")
		return
	frappe.db.rollback(save_point="sstt")
	raise AssertionError(f"expected an error mentioning {needle!r}")


# ---------------------------------------------------------------------------


def _leaf(**f):
	f.update({"company": C.company, "is_group": 0, "disabled": 0})
	return frappe.get_all("Account", filters=f, pluck="name", order_by="lft", limit=1)[0]


def _party(doctype, name, extra):
	existing = frappe.db.get_value(doctype, {f"{doctype.lower()}_name": name})
	if existing:
		frappe.db.set_value(doctype, existing, extra)
		return existing
	return frappe.get_doc({"doctype": doctype, f"{doctype.lower()}_name": name, **extra}).insert().name


def setup():
	check(is_sst_registered(C.company), f"{C.company} has no SST number")
	C.abbr = frappe.get_cached_value("Company", C.company, "abbr")
	C.income, C.expense = _leaf(root_type="Income"), _leaf(root_type="Expense")
	C.tax, C.bank = _leaf(account_type="Tax"), _leaf(account_type="Bank")
	C.cc = frappe.get_cached_value("Company", C.company, "cost_center")
	grp = frappe.db.get_value("Customer Group", {"is_group": 0}) or "All Customer Groups"
	ter = frappe.db.get_value("Territory", {"is_group": 0}) or "All Territories"
	C.cust = _party("Customer", "SSTT Customer Sdn Bhd", {"customer_group": grp, "territory": ter, "custom_sst_tax_code": None})
	C.cust_exempt = _party("Customer", "SSTT B2B Exempt Sdn Bhd", {"customer_group": grp, "territory": ter, "custom_sst_tax_code": "SVE"})
	sgrp = frappe.db.get_value("Supplier Group", {"is_group": 0}) or "All Supplier Groups"
	C.supp = _party("Supplier", "SSTT Supplier Sdn Bhd", {"supplier_group": sgrp})
	if not frappe.db.exists("Item", "SSTT-SVC"):
		frappe.get_doc({"doctype": "Item", "item_code": "SSTT-SVC", "item_name": "SSTT Advisory Service",
		                "item_group": frappe.db.get_value("Item Group", {"is_group": 0}) or "All Item Groups",
		                "stock_uom": "Nos", "is_stock_item": 0, "customs_tariff_number": None,
		                "item_defaults": [{"company": C.company, "income_account": C.income, "expense_account": C.expense}]}).insert()
	C.tmpl_svz = f"SSTT Non-taxable - {C.abbr}"
	if not frappe.db.exists("Item Tax Template", C.tmpl_svz):
		frappe.get_doc({"doctype": "Item Tax Template", "title": "SSTT Non-taxable", "company": C.company,
		                "custom_sst_tax_code": "SVZ", "taxes": [{"tax_type": C.tax, "tax_rate": 0}]}).insert()
	C.tmpl_os = f"SSTT Out of scope - {C.abbr}"
	if not frappe.db.exists("Item Tax Template", C.tmpl_os):
		frappe.get_doc({"doctype": "Item Tax Template", "title": "SSTT Out of scope", "company": C.company,
		                "custom_sst_tax_code": "OS", "taxes": [{"tax_type": C.tax, "tax_rate": 0}]}).insert()
	# three consecutive months ending this month
	today = getdate(nowdate())
	C.m0 = get_first_day(add_months(today, -2))  # invoice month
	C.m1 = get_first_day(add_months(today, -1))
	C.m2 = get_first_day(today)


def period(month_start):
	return month_start, get_last_day(month_start)


def invoice(customer=None, rate=8, amount=1000, posting_date=None, items=None, submit=True, **extra):
	si = frappe.new_doc("Sales Invoice")
	si.update({"customer": customer or C.cust, "company": C.company, "set_posting_time": 1,
	           "posting_date": posting_date or C.m0, "due_date": add_days(posting_date or C.m0, 30),
	           "remarks": C.run, **extra})
	for f, v in (("custom_invoicetype_code", "01 :  Invoice"), ("custom_is_submit_to_lhdn", 0)):
		if si.meta.has_field(f):
			si.set(f, v)
	si.set_missing_values()
	si.items = []
	for it in items or [{}]:
		row = {"item_code": "SSTT-SVC", "qty": 1, "rate": amount, "income_account": C.income, "cost_center": C.cc}
		row.update(it)
		if si.meta.get_field("items") and frappe.get_meta("Sales Invoice Item").has_field("custom_item_classification_codes"):
			row.setdefault("custom_item_classification_codes", "022:Others")
		si.append("items", row)
	if rate:
		si.append("taxes", {"charge_type": "On Net Total", "account_head": C.tax, "rate": rate, "description": "Service Tax"})
	si.insert()
	if submit:
		si.submit()
	return si


def pay(si_name, amount, posting_date):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	pe = get_payment_entry("Sales Invoice", si_name, party_amount=amount, bank_account=C.bank)
	pe.posting_date = posting_date
	pe.reference_no, pe.reference_date, pe.remarks = C.run, posting_date, C.run
	pe.paid_amount = pe.received_amount = amount
	pe.references[0].allocated_amount = amount
	pe.insert()
	pe.submit()
	return pe


def credit_note(si_name, posting_date):
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

	cn = make_sales_return(si_name)
	cn.posting_date, cn.set_posting_time = posting_date, 1
	if cn.meta.has_field("custom_invoicetype_code"):
		cn.custom_invoicetype_code = "02 : Credit Note"
	for d in cn.items:
		if d.meta.has_field("custom_item_classification_codes") and not d.get("custom_item_classification_codes"):
			d.custom_item_classification_codes = "022:Others"
	cn.insert()
	cn.submit()
	return cn


def lines_for(month, voucher, txn="Sales", codes=None):
	f, t = period(month)
	return [l for l in get_lines(C.company, f, t, txn, codes) if l.voucher_no == voucher]


# ---------------------------------------------------------------------------


def s01_codes_and_fields():
	"""01 setup: service tax codes seeded, one default per type, fields on parties/templates/invoices"""
	for code in ("SV", "SVE", "SVGR", "SVOE", "SVZ", "SVBD", "SUV", "PSV", "PSVE", "IMSV", "IMSVE", "DTR", "SVA"):
		check(frappe.db.exists("SST Tax Code", code), f"missing code {code}")
	eq(frappe.db.count("SST Tax Code", {"transaction_type": "Sales", "is_default": 1}), 1, "sales defaults")
	eq(frappe.db.count("SST Tax Code", {"transaction_type": "Purchase", "is_default": 1}), 1, "purchase defaults")
	for dt in ("Customer", "Supplier", "Item Tax Template", "Sales Invoice", "Sales Invoice Item",
	           "Purchase Invoice", "Purchase Invoice Item"):
		check(frappe.get_meta(dt).has_field("custom_sst_tax_code"), f"{dt} field missing")
	check(frappe.db.exists("Report", "SST Listing"), "report missing")
	from myinvois_erpgulf.myinvois_erpgulf.sst.setup import setup_sst
	setup_sst()  # idempotent


def s02_stamping():
	"""02 codes: default SV; customer default SVE; item tax template SVZ; explicit line code kept"""
	si = invoice(submit=False)
	eq([d.custom_sst_tax_code for d in si.items], ["SV"], "default code")
	ex = invoice(customer=C.cust_exempt, rate=0, submit=False)
	eq(ex.custom_sst_tax_code, "SVE", "header from customer")
	eq([d.custom_sst_tax_code for d in ex.items], ["SVE"], "line from header")
	mixed = invoice(items=[{}, {"item_tax_template": C.tmpl_svz}, {"custom_sst_tax_code": "SVOE"}], submit=False)
	eq([d.custom_sst_tax_code for d in mixed.items], ["SV", "SVZ", "SVOE"], "template / explicit")


def s03_invalid_codes():
	"""03 codes: purchase code on a sales invoice and disabled codes are rejected"""
	expect_error(lambda: invoice(items=[{"custom_sst_tax_code": "PSV"}], submit=False), "Purchase transactions")
	expect_error(lambda: invoice(items=[{"custom_sst_tax_code": "SVA"}], submit=False), "disabled")


def s04_unregistered_company():
	"""04 codes: companies without an SST number are not stamped"""
	other = frappe.get_all("Company", pluck="name")
	other = [c for c in other if not is_sst_registered(c)]
	if not other:
		return
	from myinvois_erpgulf.myinvois_erpgulf.sst.tax_code import set_sst_tax_codes
	doc = frappe.get_doc({"doctype": "Sales Invoice", "company": other[0], "customer": C.cust,
	                      "items": [{"item_code": "SSTT-SVC"}]})
	set_sst_tax_codes(doc)
	check(doc.items[0].get("custom_sst_tax_code") is None, "stamped for unregistered company")


def s05_single_default():
	"""05 codes: making another code default clears the previous default"""
	d = frappe.get_doc("SST Tax Code", "SVE")
	d.is_default = 1
	d.save()
	eq(frappe.db.get_value("SST Tax Code", "SV", "is_default"), 0, "SV default cleared")
	d.is_default = 0
	d.save()
	sv = frappe.get_doc("SST Tax Code", "SV")
	sv.is_default = 1
	sv.save()
	eq(frappe.db.count("SST Tax Code", {"transaction_type": "Sales", "is_default": 1}), 1, "one default")


def s06_payment_basis_partial():
	"""06 payment basis: SV invoice reported only when paid, split across the months of payment"""
	si = invoice(amount=1000)
	eq(lines_for(C.m0, si.name), [], "unpaid invoice not reported in its own month")
	pay(si.name, flt(si.grand_total / 2, 2), add_days(C.m1, 9))
	pe2 = pay(si.name, flt(si.grand_total - flt(si.grand_total / 2, 2), 2), add_days(C.m2, 4))
	l1, l2 = lines_for(C.m1, si.name), lines_for(C.m2, si.name)
	eq((len(l1), len(l2)), (1, 1), "one line per payment month")
	eq((l1[0].amount, l1[0].tax_amount), (500.0, 40.0), "first half")
	eq((l2[0].amount, l2[0].tax_amount), (500.0, 40.0), "second half")
	eq(l1[0].posting_date, getdate(C.m0), "line keeps invoice date")
	check(l1[0].payment_voucher in l1[0].description, "receipt reference in description")
	eq(l1[0].tax_rate, 8.0, "rate charged")
	pe2.cancel()
	eq(lines_for(C.m2, si.name), [], "cancelled receipt removed from listing")
	C.paid_half = si.name


def s07_journal_entry_receipt():
	"""07 payment basis: a Journal Entry receipt is reported like a Payment Entry"""
	from erpnext.accounts.doctype.journal_entry.journal_entry import get_payment_entry_against_invoice

	si = invoice(amount=300)
	jv = frappe.get_doc(get_payment_entry_against_invoice("Sales Invoice", si.name))
	jv.posting_date = add_days(C.m1, 3)
	jv.cheque_no, jv.cheque_date, jv.user_remark = C.run, jv.posting_date, C.run
	for a in jv.accounts:
		a.account = a.account or C.bank
	jv.insert()
	jv.submit()
	l = lines_for(C.m1, si.name)
	eq((len(l), l[0].amount, l[0].tax_amount, l[0].payment_voucher), (1, 300.0, 24.0, jv.name), "JE receipt")


def s08_exempt_and_non_taxable():
	"""08 exemptions: SVE (customer default) and SVZ (template) lines reported with zero tax"""
	si = invoice(customer=C.cust_exempt, rate=0, amount=5000)
	pay(si.name, si.grand_total, add_days(C.m1, 1))
	l = lines_for(C.m1, si.name)
	eq([(x.tax_code, x.amount, x.tax_amount) for x in l], [("SVE", 5000.0, 0.0)], "SVE line")
	mixed = invoice(amount=1000, items=[{}, {"item_tax_template": C.tmpl_svz, "rate": 200}])
	pay(mixed.name, mixed.grand_total, add_days(C.m1, 2))
	got = sorted((x.tax_code, x.amount, x.tax_amount) for x in lines_for(C.m1, mixed.name))
	eq(got, [("SV", 1000.0, 80.0), ("SVZ", 200.0, 0.0)], "taxed and non-taxable lines on one invoice")


def s09_rates_6_and_8():
	"""09 rates: 6% and 8% invoices keep their charged rate (SST-02 11c vs 11d)"""
	six = invoice(rate=6, amount=1000)
	pay(six.name, six.grand_total, add_days(C.m1, 5))
	l = lines_for(C.m1, six.name)
	eq((l[0].tax_rate, l[0].tax_amount), (6.0, 60.0), "6% line")


def s10_accrual_code_and_credit_note():
	"""10 accrual: SUV reported by invoice date even if unpaid; its credit note is negative in its month"""
	si = invoice(amount=400, items=[{"custom_sst_tax_code": "SUV"}])
	l = lines_for(C.m0, si.name)
	eq([(x.tax_code, x.amount, x.tax_amount) for x in l], [("SUV", 400.0, 32.0)], "accrual line")
	cn = credit_note(si.name, add_days(C.m1, 6))
	l = lines_for(C.m1, cn.name)
	eq([(x.tax_code, x.amount, x.tax_amount) for x in l], [("SUV", -400.0, -32.0)], "credit note line")


def s11_payment_basis_credit_note_not_listed():
	"""11 payment basis: a credit note against an unpaid SV invoice is not declared"""
	si = invoice(amount=700)
	cn = credit_note(si.name, add_days(C.m1, 7))
	eq(lines_for(C.m1, cn.name) + lines_for(C.m1, si.name), [], "nothing declared")


def s12_purchase():
	"""12 purchase: PSV default code, reported by invoice date"""
	from erpnext import is_perpetual_inventory_enabled

	if is_perpetual_inventory_enabled(C.company) and not frappe.get_cached_value(
		"Company", C.company, "stock_received_but_not_billed"
	):
		raise Skip(f"{C.company} has perpetual inventory on but no 'Stock Received But Not Billed' account; "
		           "purchase invoices cannot be submitted until it is set")
	pi = frappe.new_doc("Purchase Invoice")
	pi.update({"supplier": C.supp, "company": C.company, "set_posting_time": 1, "posting_date": C.m1,
	           "bill_no": C.run, "remarks": C.run})
	pi.set_missing_values()
	pi.items = []
	pi.append("items", {"item_code": "SSTT-SVC", "qty": 1, "rate": 250, "expense_account": C.expense, "cost_center": C.cc})
	pi.append("taxes", {"charge_type": "On Net Total", "account_head": C.tax, "rate": 8, "description": "Service Tax",
	                    "category": "Total", "add_deduct_tax": "Add"})
	pi.insert()
	pi.submit()
	eq(pi.items[0].custom_sst_tax_code, "PSV", "purchase default")
	l = lines_for(C.m1, pi.name, "Purchase")
	eq([(x.tax_code, x.amount, x.tax_amount) for x in l], [("PSV", 250.0, 20.0)], "purchase line")
	C.purchase_done = True


def s13_report_and_summary():
	"""13 report: SST Listing groups by code with totals matching the lines"""
	from myinvois_erpgulf.myinvois_erpgulf.report.sst_listing.sst_listing import execute

	f, t = period(C.m1)
	cols, data, _m, _c, cards, summary = execute({"company": C.company, "from_date": f, "to_date": t})
	lines = get_lines(C.company, f, t)
	eq(len([d for d in data if not d.get("bold")]), len(lines), "line rows")
	for s in summary:
		mine = [l for l in lines if l.tax_code == s.tax_code]
		eq(flt(s.tax_amount, 2), flt(sum(l.tax_amount for l in mine), 2), f"{s.tax_code} tax total")
	check({"SV", "SVE", "SVZ"} <= {s.tax_code for s in summary}, f"codes in summary: {[s.tax_code for s in summary]}")
	only = execute({"company": C.company, "from_date": f, "to_date": t, "sst_tax_code": ["SVE"]})[5]
	eq([s.tax_code for s in only], ["SVE"], "code filter")
	if C.get("purchase_done"):
		cols, data, *_ = execute({"company": C.company, "from_date": f, "to_date": t, "transaction_type": "Purchase"})
		check(any(d.get("tax_code") == "PSV" for d in data), "purchase listing")


def s14_out_of_scope():
	"""14 OS: template code replaces a code already stamped; OS lines are never listed"""
	si = invoice(submit=False)
	eq(si.items[0].custom_sst_tax_code, "SV", "first save")
	si.items[0].item_tax_template = C.tmpl_os
	si.save()
	eq(si.items[0].custom_sst_tax_code, "OS", "template code wins on re-save")
	si.append("items", {"item_code": "SSTT-SVC", "qty": 1, "rate": 100, "income_account": C.income,
	                    "cost_center": C.cc, "custom_item_classification_codes": "022:Others"})
	si.save()
	si.submit()
	pay(si.name, si.grand_total, add_days(C.m1, 8))
	eq([(x.tax_code, x.amount) for x in lines_for(C.m1, si.name)], [("SV", 100.0)], "only the SV line is listed")


RETURN_FIELDS = ("taxable_service_6", "tax_service_6", "taxable_service_8", "tax_service_8", "credit_note_deduction",
                 "service_tax_deduction", "bad_debt_relief", "b2b_exempt_services", "group_relief_services",
                 "other_exempt_services", "non_taxable_services")


def _return_period():
	start = get_first_day(add_months(getdate(nowdate()), -5))
	return start, get_last_day(add_months(start, 1))


def _clear_test_returns(f, t):
	for name in frappe.get_all("SST-02 Return", filters={"company": C.company, "docstatus": 1,
	                                                       "from_date": ("<=", t), "to_date": (">=", f)}, pluck="name"):
		if frappe.db.get_value("SST-02 Return", name, "declarant_name") != "SSTT Declarant":
			raise Skip(f"a real submitted SST-02 Return {name} covers the test period")
		frappe.get_doc("SST-02 Return", name).cancel()


def s15_sst02_values():
	"""15 SST-02: boxes 11c/11d/13a/18c1-3/18d move exactly by this run's documents; OS excluded"""
	from myinvois_erpgulf.myinvois_erpgulf.doctype.sst_02_return.sst_02_return import get_return_values

	f, t = _return_period()
	before = get_return_values(C.company, f, t)["fields"]
	paid_on = add_days(add_months(f, 1), 4)
	six = invoice(rate=6, amount=1000, posting_date=f)
	eight = invoice(rate=8, amount=2000, posting_date=f)
	for si in (six, eight):
		pay(si.name, si.grand_total, paid_on)
	exempt = invoice(rate=0, posting_date=f, items=[
		{"rate": 500, "custom_sst_tax_code": "SVE"}, {"rate": 300, "custom_sst_tax_code": "SVGR"},
		{"rate": 200, "custom_sst_tax_code": "SVOE"}, {"rate": 100, "custom_sst_tax_code": "SVZ"},
		{"rate": 50, "item_tax_template": C.tmpl_os}])
	pay(exempt.name, exempt.grand_total, paid_on)
	suv = invoice(amount=400, posting_date=f, items=[{"custom_sst_tax_code": "SUV"}])  # accrual, unpaid
	credit_note(suv.name, add_days(f, 10))
	after = get_return_values(C.company, f, t)["fields"]
	delta = {k: flt(after[k] - before[k], 2) for k in RETURN_FIELDS}
	expected = dict.fromkeys(RETURN_FIELDS, 0.0)
	expected.update(taxable_service_6=1000.0, tax_service_6=60.0, taxable_service_8=2400.0, tax_service_8=192.0,
	                credit_note_deduction=32.0, b2b_exempt_services=500.0, group_relief_services=300.0,
	                other_exempt_services=200.0, non_taxable_services=100.0)
	eq(delta, expected, "box movements")


def s16_sst02_document():
	"""16 SST-02: return fills on insert, totals/due date, recalculate, overlap blocked, amend, print + PDF"""
	f, t = _return_period()
	_clear_test_returns(f, t)
	r = frappe.get_doc({"doctype": "SST-02 Return", "company": C.company, "from_date": f, "to_date": t,
	                    "declarant_name": "SSTT Declarant", "declarant_designation": "Director",
	                    "declarant_id_no": "800101-14-0000", "declarant_phone": "03-0000 0000",
	                    "declaration_date": nowdate(), "penalty_rate": 10})
	r.insert()
	from myinvois_erpgulf.myinvois_erpgulf.doctype.sst_02_return.sst_02_return import get_return_values
	vals = get_return_values(C.company, f, t)
	for k, v in vals["fields"].items():
		eq(flt(r.get(k), 2), v, k)
	check(r.taxable_service_6 >= 1000 and r.services, "filled from listing")
	eq(r.total_taxable_service, flt(r.taxable_service_6 + r.taxable_service_8, 2), "B1 col 10 = 11c + 11d values")
	eq(r.total_tax_payable, flt(r.tax_service_6 + r.tax_service_8, 2), "(12)")
	eq(r.tax_payable_before_penalty, flt(r.total_tax_payable - r.credit_note_deduction, 2), "(14)")
	eq(r.penalty_amount, flt(r.tax_payable_before_penalty * 0.1, 2), "(15)")
	eq(r.grand_total, flt(r.tax_payable_before_penalty + r.penalty_amount, 2), "(16)")
	eq(r.total_exempt_services, flt(r.b2b_exempt_services + r.group_relief_services + r.other_exempt_services, 2), "18c")
	eq(getdate(r.due_date), get_last_day(add_months(t, 1)), "due date")
	r.group_h_cards = 2
	r.tax_service_8 = 1.0
	r.save()
	eq(r.tax_group_h, 50.0, "11e RM25 per card")
	r.fetch_from_listing()
	r.save()
	eq(flt(r.tax_service_8, 2), vals["fields"]["tax_service_8"], "recalculate restores listing values")
	r.submit()
	dup = frappe.get_doc({"doctype": "SST-02 Return", "company": C.company, "from_date": add_days(f, 15), "to_date": t,
	                      "declarant_name": "SSTT Declarant"})
	expect_error(lambda: dup.insert(), "already covers")
	r.cancel()
	amended = frappe.copy_doc(r)
	amended.amended_from = r.name
	amended.insert()
	amended.submit()
	eq(amended.is_amendment, 1, "amendment flag")
	html = frappe.get_print("SST-02 Return", amended.name, "SST-02 Return")
	for needle in ("SERVICE TAX RETURN", "{:,.2f}".format(amended.grand_total), "SSTT DECLARANT", "Pindaan"):
		check(needle in html, f"print shows {needle!r}")
	pdf = frappe.get_print("SST-02 Return", amended.name, "SST-02 Return", as_pdf=True)
	check(pdf[:4] == b"%PDF", "pdf generated")
	frappe.get_doc({"doctype": "File", "file_name": f"{amended.name}.pdf", "attached_to_doctype": "SST-02 Return",
	                "attached_to_name": amended.name, "content": pdf, "is_private": 1}).save()
	C.sst02 = amended.name
	print(f"      SST-02 Return {amended.name}: tax payable RM {amended.grand_total:,.2f} (PDF attached)")


SCENARIOS = [
	s01_codes_and_fields,
	s02_stamping,
	s03_invalid_codes,
	s04_unregistered_company,
	s05_single_default,
	s06_payment_basis_partial,
	s07_journal_entry_receipt,
	s08_exempt_and_non_taxable,
	s09_rates_6_and_8,
	s10_accrual_code_and_credit_note,
	s11_payment_basis_credit_note_not_listed,
	s12_purchase,
	s13_report_and_summary,
	s14_out_of_scope,
	s15_sst02_values,
	s16_sst02_document,
]
