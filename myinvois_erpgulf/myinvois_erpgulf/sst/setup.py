"""SST (Malaysian Sales & Service Tax) setup: custom fields and default Service Tax codes.

Runs on install and on every migrate. Idempotent: fields are created/updated, codes are only
inserted when missing, so codes edited by users are never overwritten.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

MODULE = "Myinvois Erpgulf"

# Service Tax codes (Royal Malaysian Customs). Sales tax codes are not included yet.
# (code, description, transaction_type, tax_rate, basis, sst02_field, is_default, disabled[, not_reported])
SERVICE_TAX_CODES = (
	("SV", "Service Tax charged on taxable services (8%, or 6% for prescribed services) based on payment basis",
	 "Sales", 8, "Payment", "11c/d", 1, 0),
	("SVA", "Service Tax charged on taxable services based on accrual/billing basis",
	 "Sales", 8, "Accrual", "11c/d", 0, 1),
	("SUV", "Service own used / free service, taxable on accrual/billing basis",
	 "Sales", 8, "Accrual", "11c/d", 0, 0),
	("SVE", "Service Tax exempted between same service providers in Group G (excluding item j and k) or in "
	 "Group I (item 8 only) or in Group J (B2B exemption)", "Sales", 0, "Payment", "18c1", 0, 0),
	("SVGR", "Service Tax exempted related to Intra Group Relief", "Sales", 0, "Payment", "18c2", 0, 0),
	("SVOE", "Service Tax exempted - Others (e.g. non-reviewable contracts exempted for 1 year)",
	 "Sales", 0, "Payment", "18c3", 0, 0),
	("SVZ", "Non-taxable services (e.g. export, special area, designated area, residential buildings, "
	 "related public amenities)", "Sales", 0, "Payment", "18d", 0, 0),
	("SVBD", "Service Tax bad debt relief, claimable within 6 years from the taxable service date, subject "
	 "to DG approval", "Sales", 8, "Accrual", "13d", 0, 0),
	("OS", "Out of scope: not a supply of taxable service (e.g. disbursements paid on behalf of the customer). "
	 "Not reported in the SST Listing or SST-02", "Sales", 0, "Accrual", "", 0, 0, 1),
	("PSV", "Purchase Service Tax (8% / 6%)", "Purchase", 8, "Accrual", "", 1, 0),
	("PSVE", "Purchase Service Tax exempted", "Purchase", 0, "Accrual", "", 0, 0),
	("IMSV", "Imported Service Tax: taxable services acquired from a company outside Malaysia. Non-SST "
	 "registered persons report in SST-02A; Service Tax registered persons report in SST-02",
	 "Purchase", 8, "Accrual", "", 0, 0),
	("IMSVE", "Imported Service Tax exempted between same service providers in Group G (excluding item j "
	 "and k) or in Group I item 8 only", "Purchase", 0, "Accrual", "", 0, 0),
	("DTR", "Digital tax refund granted under section 34(3)(b) Service Tax Act 2018 by the offsetting "
	 "method based on the actual amount paid", "Purchase", 8, "Accrual", "13c", 0, 0),
)


def _code_field(insert_after, label="SST Tax Code", **extra):
	return {
		"fieldname": "custom_sst_tax_code",
		"fieldtype": "Link",
		"options": "SST Tax Code",
		"label": label,
		"insert_after": insert_after,
		"module": MODULE,
		**extra,
	}


def get_custom_fields():
	line_help = (
		"Filled on save. The Item Tax Template's code always applies; otherwise the value entered here, "
		"else the invoice's SST Tax Code, else the default code. Used by the SST Listing and SST-02."
	)
	return {
		"Customer": [_code_field("custom_sst_number", "Default SST Tax Code",
		                         description="e.g. SVE for customers covered by the B2B exemption.")],
		"Supplier": [_code_field("custom_sst_number", "Default SST Tax Code")],
		"Item Tax Template": [_code_field("custom_malaysia_tax_category")],
		"Sales Invoice": [_code_field("taxes_and_charges", fetch_from="customer.custom_sst_tax_code",
		                              fetch_if_empty=1, print_hide=1)],
		"Purchase Invoice": [_code_field("taxes_and_charges", fetch_from="supplier.custom_sst_tax_code",
		                                 fetch_if_empty=1, print_hide=1)],
		"Sales Invoice Item": [_code_field("item_tax_template", description=line_help, print_hide=1)],
		"Purchase Invoice Item": [_code_field("item_tax_template", description=line_help, print_hide=1)],
	}


def ensure_service_tax_codes():
	for code, description, txn, rate, basis, field, is_default, disabled, *rest in SERVICE_TAX_CODES:
		if frappe.db.exists("SST Tax Code", code):
			continue
		if is_default and frappe.db.exists("SST Tax Code", {"transaction_type": txn, "is_default": 1}):
			is_default = 0
		frappe.get_doc(
			{
				"doctype": "SST Tax Code",
				"code": code,
				"description": description,
				"transaction_type": txn,
				"tax_type": "Service Tax",
				"tax_rate": rate,
				"basis": basis,
				"sst02_field": field,
				"is_default": is_default,
				"disabled": disabled,
				"not_reported": rest[0] if rest else 0,
			}
		).insert(ignore_permissions=True)


def setup_sst():
	create_custom_fields(get_custom_fields(), update=True)
	ensure_service_tax_codes()
