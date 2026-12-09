"""Stamp an SST Tax Code on every Sales / Purchase Invoice line (validate).

Resolution per line: the Item Tax Template's code (always wins, so changing a line's template
changes its code) > value already on the line > invoice header code > party default (fetched
into the header) > default code for the transaction type.
Runs on validate, after other apps' before_validate hooks have set item tax templates.
Only for companies with an SST registration number.
"""

import frappe
from frappe import _
from frappe.utils import cstr

FIELD = "custom_sst_tax_code"
TRANSACTION_TYPE = {"Sales Invoice": "Sales", "Purchase Invoice": "Purchase"}
PARTY_FIELD = {"Sales Invoice": ("Customer", "customer"), "Purchase Invoice": ("Supplier", "supplier")}


def is_sst_registered(company):
	if not company or not frappe.get_meta("Company").has_field("custom_sst_number"):
		return False
	sst = cstr(frappe.get_cached_value("Company", company, "custom_sst_number")).strip().upper()
	return bool(sst) and sst not in ("NA", "N/A", "-")


def default_code(transaction_type):
	return frappe.db.get_value(
		"SST Tax Code", {"transaction_type": transaction_type, "is_default": 1, "disabled": 0}, "name"
	)


def set_sst_tax_codes(doc, method=None):
	if not frappe.get_meta(doc.doctype).has_field(FIELD) or not is_sst_registered(doc.company):
		return
	txn = TRANSACTION_TYPE[doc.doctype]

	if not doc.get(FIELD):
		party_type, party_field = PARTY_FIELD[doc.doctype]
		if doc.get(party_field):
			doc.set(FIELD, frappe.db.get_value(party_type, doc.get(party_field), FIELD))

	fallback = doc.get(FIELD) or default_code(txn)
	template_codes = {}
	for d in doc.get("items") or []:
		code = None
		if d.get("item_tax_template"):
			if d.item_tax_template not in template_codes:
				template_codes[d.item_tax_template] = frappe.db.get_value(
					"Item Tax Template", d.item_tax_template, FIELD
				)
			code = template_codes[d.item_tax_template]
		d.set(FIELD, code or d.get(FIELD) or fallback)

	_validate_codes(doc, txn)


def _validate_codes(doc, txn):
	codes = {doc.get(FIELD)} | {d.get(FIELD) for d in doc.get("items") or []}
	for code in filter(None, codes):
		info = frappe.get_cached_value("SST Tax Code", code, ["transaction_type", "disabled"], as_dict=True)
		if not info:
			continue
		if info.transaction_type != txn:
			frappe.throw(
				_("SST Tax Code {0} is for {1} transactions and cannot be used on a {2}.").format(
					frappe.bold(code), info.transaction_type, doc.doctype
				)
			)
		if info.disabled:
			frappe.throw(_("SST Tax Code {0} is disabled.").format(frappe.bold(code)))
