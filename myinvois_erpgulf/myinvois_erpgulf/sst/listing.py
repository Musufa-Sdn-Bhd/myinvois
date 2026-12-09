"""SST listing engine: taxable/exempt lines per SST Tax Code for a period.

Shared by the "SST Listing" report and (later) the SST-02 return.

Sales lines
    Accrual-basis codes: invoice / credit-note lines whose posting date is in the period.
    Payment-basis codes (Service Tax default): for every receipt allocated to an invoice in the
    period (Payment Entry, Journal Entry, POS payment), the invoice's lines are reported in the
    proportion paid. The line keeps the invoice date and shows the receipt reference, as on
    Customs listings ("... (OR 0726-007)"). Credit notes against payment-basis invoices are not
    listed: the credited part is never received, so it is never declared.
Purchase lines
    Always by invoice posting date.
Codes marked "Out of Scope (Not Reported)" (OS) are never listed.
All amounts are in company currency (RM).
"""

from collections import OrderedDict, defaultdict

import frappe
from frappe.query_builder.functions import Sum
from frappe.utils import cstr, flt, getdate, strip_html

FIELD = "custom_sst_tax_code"


def get_codes(transaction_type=None):
	filters = {"transaction_type": transaction_type} if transaction_type else {}
	return {
		c.name: c
		for c in frappe.get_all(
			"SST Tax Code",
			filters=filters,
			fields=["name", "description", "transaction_type", "tax_rate", "basis", "sst02_field", "disabled",
			        "not_reported"],
			order_by="code asc",
		)
	}


def get_lines(company, from_date, to_date, transaction_type="Sales", tax_codes=None):
	from_date, to_date = getdate(from_date), getdate(to_date)
	codes = {k: v for k, v in get_codes(transaction_type).items() if not v.not_reported}
	if tax_codes:
		wanted = set(tax_codes if isinstance(tax_codes, list | tuple | set) else [tax_codes])
		codes = {k: v for k, v in codes.items() if k in wanted}
	if not codes:
		return []

	if transaction_type == "Purchase":
		lines = _accrual_lines("Purchase Invoice", company, from_date, to_date, codes)
	else:
		accrual = {k: v for k, v in codes.items() if v.basis == "Accrual"}
		payment = {k: v for k, v in codes.items() if v.basis == "Payment"}
		lines = _accrual_lines("Sales Invoice", company, from_date, to_date, accrual)
		lines += _payment_lines(company, from_date, to_date, payment)

	order = list(codes)
	lines.sort(key=lambda r: (order.index(r.tax_code), r.posting_date, r.voucher_no, r.payment_date or r.posting_date))
	return lines


def summarize(lines):
	"""Totals per tax code, in code order of first appearance."""
	out = OrderedDict()
	for r in lines:
		s = out.setdefault(
			r.tax_code,
			frappe._dict(tax_code=r.tax_code, description=r.code_description, sst02_field=r.sst02_field,
			             tax_rate=r.code_rate, amount=0.0, tax_amount=0.0, total=0.0, count=0),
		)
		s.amount += r.amount
		s.tax_amount += r.tax_amount
		s.total += r.total
		s.count += 1
	for s in out.values():
		s.amount, s.tax_amount, s.total = flt(s.amount, 2), flt(s.tax_amount, 2), flt(s.total, 2)
	return list(out.values())


# ---------------------------------------------------------------------------


def _invoice_items(doctype, names=None, company=None, from_date=None, to_date=None, codes=None):
	party = "customer" if doctype == "Sales Invoice" else "supplier"
	inv = frappe.qb.DocType(doctype)
	item = frappe.qb.DocType(f"{doctype} Item")
	master = frappe.qb.DocType("Item")
	q = (
		frappe.qb.from_(item)
		.join(inv).on(inv.name == item.parent)
		.left_join(master).on(master.name == item.item_code)
		.select(
			inv.name.as_("voucher_no"), inv.posting_date, getattr(inv, party).as_("party"),
			getattr(inv, f"{party}_name").as_("party_name"), inv.is_return,
			item.name.as_("item_row"), item.item_code, item.item_name, item.description,
			item.base_net_amount, getattr(item, FIELD).as_("tax_code"), master.customs_tariff_number.as_("tariff_code"),
		)
		.where((inv.docstatus == 1) & (getattr(item, FIELD).isin(list(codes))))
		.orderby(inv.posting_date).orderby(inv.name).orderby(item.idx)
	)
	if names is not None:
		q = q.where(inv.name.isin(list(names) or [""]))
	if company:
		q = q.where(inv.company == company)
	if from_date and to_date:
		q = q.where(inv.posting_date[from_date:to_date])
	return q.run(as_dict=True)


def _item_taxes(doctype, invoice_names):
	"""item_row -> (tax amount, rate charged) from Item Wise Tax Detail (company currency)."""
	if not invoice_names:
		return {}
	rows = frappe.db.sql(
		"""
		select item_row, sum(amount) as amount, sum(case when amount != 0 then rate else 0 end) as rate
		from `tabItem Wise Tax Detail`
		where parenttype = %s and parent in %s
		group by item_row
		""",
		(doctype, tuple(invoice_names)),
		as_dict=True,
	)
	return {r.item_row: (flt(r.amount), flt(r.rate)) for r in rows}


def _make_line(doctype, row, code, taxes, ratio=1.0, payment=None):
	tax_amount, rate = taxes.get(row.item_row, (0.0, 0.0))
	amount = flt(flt(row.base_net_amount) * ratio, 2)
	tax_amount = flt(tax_amount * ratio, 2)
	description = strip_html(cstr(row.description)).strip() or cstr(row.item_name)
	if payment:
		description = f"{description} ({payment.voucher_no})"
	return frappe._dict(
		posting_date=row.posting_date,
		voucher_type=doctype,
		voucher_no=row.voucher_no,
		party=row.party,
		party_name=row.party_name,
		description=description,
		tariff_code=row.tariff_code,
		tax_code=row.tax_code,
		code_description=code.description,
		code_rate=flt(code.tax_rate),
		basis=code.basis,
		sst02_field=code.sst02_field,
		tax_rate=rate if tax_amount else 0.0,
		amount=amount,
		tax_amount=tax_amount,
		total=flt(amount + tax_amount, 2),
		is_return=row.is_return,
		payment_voucher_type=payment.voucher_type if payment else None,
		payment_voucher=payment.voucher_no if payment else None,
		payment_date=payment.posting_date if payment else None,
		paid_ratio=ratio if payment else None,
	)


def _accrual_lines(doctype, company, from_date, to_date, codes):
	if not codes:
		return []
	rows = _invoice_items(doctype, company=company, from_date=from_date, to_date=to_date, codes=codes)
	taxes = _item_taxes(doctype, {r.voucher_no for r in rows})
	return [_make_line(doctype, r, codes[r.tax_code], taxes) for r in rows]


def _payment_lines(company, from_date, to_date, codes):
	if not codes:
		return []
	ple = frappe.qb.DocType("Payment Ledger Entry")
	receipts = (
		frappe.qb.from_(ple)
		.select(
			ple.against_voucher_no.as_("invoice"), ple.voucher_type, ple.voucher_no, ple.posting_date,
			Sum(ple.amount).as_("amount"),
		)
		.where(
			(ple.company == company)
			& (ple.delinked == 0)
			& (ple.against_voucher_type == "Sales Invoice")
			& (ple.posting_date[from_date:to_date])
			& (
				ple.voucher_type.isin(["Payment Entry", "Journal Entry"])
				# POS / "Include Payment" invoices pay themselves
				| ((ple.voucher_type == "Sales Invoice") & (ple.voucher_no == ple.against_voucher_no) & (ple.amount < 0))
			)
		)
		.groupby(ple.against_voucher_no, ple.voucher_type, ple.voucher_no, ple.posting_date)
		.run(as_dict=True)
	)
	receipts = [r for r in receipts if flt(r.amount)]
	if not receipts:
		return []

	invoices = {r.invoice for r in receipts}
	billed = dict(
		frappe.db.sql(
			"""
			select against_voucher_no, sum(amount) from `tabPayment Ledger Entry`
			where delinked = 0 and against_voucher_type = 'Sales Invoice' and voucher_type = 'Sales Invoice'
				and voucher_no = against_voucher_no and amount > 0 and against_voucher_no in %s
			group by against_voucher_no
			""",
			(tuple(invoices),),
		)
	)
	rows_by_invoice = defaultdict(list)
	for row in _invoice_items("Sales Invoice", names=invoices, codes=codes):
		if not row.is_return:
			rows_by_invoice[row.voucher_no].append(row)
	taxes = _item_taxes("Sales Invoice", set(rows_by_invoice))

	lines = []
	for receipt in receipts:
		total = flt(billed.get(receipt.invoice))
		if not total or receipt.invoice not in rows_by_invoice:
			continue
		ratio = -flt(receipt.amount) / total
		for row in rows_by_invoice[receipt.invoice]:
			lines.append(_make_line("Sales Invoice", row, codes[row.tax_code], taxes, ratio, receipt))
	return lines
