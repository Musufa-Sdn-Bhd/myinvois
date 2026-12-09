# Copyright (c) 2026, ERPGulf and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from myinvois_erpgulf.myinvois_erpgulf.sst.listing import get_lines, summarize


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not (filters.company and filters.from_date and filters.to_date):
		return get_columns(filters), []

	txn = filters.transaction_type or "Sales"
	lines = get_lines(filters.company, filters.from_date, filters.to_date, txn, filters.sst_tax_code)
	summary = summarize(lines)

	data = []
	by_code = {}
	for line in lines:
		by_code.setdefault(line.tax_code, []).append(line)
	for s in summary:
		data.append({"description": f"{txn} - {s.tax_code}", "bold": 1, "indent": 0})
		for line in by_code[s.tax_code]:
			data.append({**line, "indent": 1})
		data.append({"tax_code": _("Total {0}").format(s.tax_code), "amount": s.amount, "tax_amount": s.tax_amount,
		             "total": s.total, "bold": 1, "is_total": 1, "indent": 0,
		             "code": s.tax_code, "code_description": s.description, "code_rate": s.tax_rate})

	report_summary = [
		{"label": _("Taxable / Exempt Amount"), "value": sum(s.amount for s in summary), "datatype": "Currency"},
		{"label": _("Tax Amount"), "value": sum(s.tax_amount for s in summary), "datatype": "Currency",
		 "indicator": "Blue"},
		{"label": _("Total"), "value": sum(s.total for s in summary), "datatype": "Currency"},
	]
	return get_columns(filters), data, None, None, report_summary, summary


def get_columns(filters):
	party = _("Supplier") if (filters or {}).get("transaction_type") == "Purchase" else _("Customer")
	return [
		{"fieldname": "posting_date", "label": _("Date"), "fieldtype": "Date", "width": 95},
		{"fieldname": "voucher_type", "label": _("Voucher Type"), "fieldtype": "Data", "hidden": 1},
		{"fieldname": "voucher_no", "label": _("Doc No"), "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 160},
		{"fieldname": "party_name", "label": party, "fieldtype": "Data", "width": 200},
		{"fieldname": "description", "label": _("Description"), "fieldtype": "Data", "width": 280},
		{"fieldname": "tariff_code", "label": _("Tariff Code"), "fieldtype": "Data", "width": 90},
		{"fieldname": "tax_code", "label": _("Tax Type"), "fieldtype": "Data", "width": 90},
		{"fieldname": "tax_rate", "label": _("Tax Rate"), "fieldtype": "Percent", "width": 75},
		{"fieldname": "amount", "label": _("Amount"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "tax_amount", "label": _("Tax Amt"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "total", "label": _("Total Amount"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "payment_voucher_type", "label": _("Payment Type"), "fieldtype": "Data", "hidden": 1},
		{"fieldname": "payment_voucher", "label": _("Payment"), "fieldtype": "Dynamic Link", "options": "payment_voucher_type", "width": 150},
		{"fieldname": "payment_date", "label": _("Payment Date"), "fieldtype": "Date", "width": 95},
	]
