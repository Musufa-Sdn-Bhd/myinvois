# Copyright (c) 2026, ERPGulf and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class SSTTaxCode(Document):
	def validate(self):
		self.code = (self.code or "").strip().upper()
		if self.is_default and self.disabled:
			frappe.throw(_("A disabled SST Tax Code cannot be the default."))

	def on_update(self):
		if self.is_default:
			# one default per transaction type
			frappe.db.set_value(
				"SST Tax Code",
				{"transaction_type": self.transaction_type, "is_default": 1, "name": ("!=", self.name)},
				"is_default",
				0,
			)
