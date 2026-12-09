# Copyright (c) 2026, ERPGulf and contributors
# For license information, please see license.txt

"""SST-02 (Service Tax) return, filled from the SST Listing engine and then adjustable.

Mapping from SST Tax Code "SST-02 Field":
    11c/d  value and tax charged go to 11(c) when charged at 6%, else 11(d) (8%); Part B1 col (10)
           is the same value grouped by service type (Item customs tariff code).
           Credit notes on accrual codes (SUV): their tax is 13(a).
    13c    (purchase, e.g. DTR) tax amount
    13d    (SVBD) tax amount
    18c1 / 18c2 / 18c3 / 18d  value
Codes marked Out of Scope (OS) are never included.
"""

from collections import OrderedDict

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_months, flt, get_last_day, getdate

from myinvois_erpgulf.myinvois_erpgulf.sst.listing import get_lines

GROUP_H_RATE_PER_CARD = 25
AMOUNT_FIELDS = (
	"taxable_service_6", "tax_service_6", "taxable_service_8", "tax_service_8", "credit_note_deduction",
	"service_tax_deduction", "bad_debt_relief", "b2b_exempt_services", "group_relief_services",
	"other_exempt_services", "non_taxable_services",
)
EXEMPT_FIELDS = {"18c1": "b2b_exempt_services", "18c2": "group_relief_services", "18c3": "other_exempt_services",
                 "18d": "non_taxable_services"}


class SST02Return(Document):
	def before_insert(self):
		if not self.services and not any(flt(self.get(f)) for f in AMOUNT_FIELDS):
			self.fetch_from_listing()

	def validate(self):
		if getdate(self.to_date) < getdate(self.from_date):
			frappe.throw(_("Taxable Period Until cannot be before Taxable Period From."))
		self.due_date = get_last_day(add_months(self.to_date, 1))
		self.is_amendment = 1 if self.amended_from else 0
		self.validate_overlap()
		self.calculate_totals()

	def validate_overlap(self):
		other = frappe.db.get_value(
			"SST-02 Return",
			{
				"company": self.company,
				"return_type": self.return_type,
				"docstatus": 1,
				"name": ("!=", self.name),
				"from_date": ("<=", self.to_date),
				"to_date": (">=", self.from_date),
			},
			"name",
		)
		if other:
			frappe.throw(
				_("SST-02 Return {0} already covers part of this period. Cancel and amend it instead.").format(
					frappe.get_desk_link("SST-02 Return", other)
				)
			)

	def calculate_totals(self):
		for total, col in (
			("total_value_of_work", "value_of_work"),
			("total_free_service", "value_of_free_service"),
			("total_taxable_service", "value_of_taxable_service"),
		):
			self.set(total, flt(sum(flt(d.get(col)) for d in self.services), 2))

		self.tax_group_h = flt((self.group_h_cards or 0) * GROUP_H_RATE_PER_CARD, 2)
		self.total_tax_payable = flt(flt(self.tax_service_6) + flt(self.tax_service_8) + self.tax_group_h, 2)
		self.tax_payable_before_penalty = flt(
			self.total_tax_payable
			- flt(self.credit_note_deduction)
			- flt(self.sales_tax_deduction)
			- flt(self.service_tax_deduction)
			- flt(self.bad_debt_relief)
			- flt(self.sales_tax_deduction_adjustment),
			2,
		)
		if flt(self.penalty_rate):
			self.penalty_amount = flt(self.tax_payable_before_penalty * flt(self.penalty_rate) / 100, 2)
		self.grand_total = flt(self.tax_payable_before_penalty + flt(self.penalty_amount), 2)
		self.total_exempt_services = flt(
			flt(self.b2b_exempt_services) + flt(self.group_relief_services) + flt(self.other_exempt_services), 2
		)

	@frappe.whitelist()
	def fetch_from_listing(self):
		"""Fill the return from the SST Listing for the period (manual adjustments are replaced)."""
		if self.docstatus != 0:
			frappe.throw(_("Only a draft return can be recalculated."))
		values = get_return_values(self.company, self.from_date, self.to_date)
		self.update(values["fields"])
		self.set("services", values["services"])
		if not self.is_new():
			self.calculate_totals()
		return values


def _rate_bucket(line):
	rate = line.tax_rate if flt(line.tax_amount) else line.code_rate
	return 6 if abs(flt(rate) - 6) < 0.5 else 8


def get_return_values(company, from_date, to_date):
	out = dict.fromkeys(AMOUNT_FIELDS, 0.0)
	services = OrderedDict()

	for line in get_lines(company, from_date, to_date, "Sales"):
		field = line.sst02_field
		if field == "11c/d":
			if line.is_return:
				out["credit_note_deduction"] -= flt(line.tax_amount)
				continue
			rate = _rate_bucket(line)
			out[f"taxable_service_{rate}"] += flt(line.amount)
			out[f"tax_service_{rate}"] += flt(line.tax_amount)
			key = line.tariff_code or ""
			row = services.setdefault(key, {"service_type_code": key, "value_of_work": 0.0,
			                                "value_of_free_service": 0.0, "value_of_taxable_service": 0.0})
			row["value_of_taxable_service"] += flt(line.amount)
		elif field == "13d":
			out["bad_debt_relief"] += abs(flt(line.tax_amount))
		elif field in EXEMPT_FIELDS:
			out[EXEMPT_FIELDS[field]] += flt(line.amount)

	for line in get_lines(company, from_date, to_date, "Purchase"):
		if line.sst02_field == "13c":
			out["service_tax_deduction"] += flt(line.tax_amount)

	rows = []
	for code, row in services.items():
		description = code and frappe.db.get_value("Customs Tariff Number", code, "description")
		row["description"] = description or (_("Taxable services ({0})").format(code) if code else _("Taxable services"))
		row["value_of_taxable_service"] = flt(row["value_of_taxable_service"], 2)
		rows.append(row)
	return {"fields": {k: flt(v, 2) for k, v in out.items()}, "services": rows}
