// Copyright (c) 2026, ERPGulf and contributors
// For license information, please see license.txt

frappe.ui.form.on("SST-02 Return", {
	setup(frm) {
		frm.set_query("company", () => ({ filters: { custom_sst_number: ["not in", ["", "NA"]] } }));
	},

	refresh(frm) {
		if (frm.doc.docstatus === 0 && !frm.is_new()) {
			frm.add_custom_button(__("Recalculate from SST Listing"), () => {
				frappe.confirm(
					__("Replace the amounts on this return with the values from the SST Listing? Manual adjustments will be lost."),
					() => frm.call("fetch_from_listing").then(() => frm.dirty() || frm.refresh())
				);
			});
		}
		if (frm.doc.company && frm.doc.from_date && frm.doc.to_date) {
			frm.add_custom_button(__("SST Listing"), () => {
				frappe.route_options = {
					company: frm.doc.company,
					from_date: frm.doc.from_date,
					to_date: frm.doc.to_date,
				};
				frappe.set_route("query-report", "SST Listing");
			}, __("View"));
		}
	},

	from_date(frm) {
		// Service Tax taxable periods are normally two months
		if (frm.doc.from_date) {
			const end = frappe.datetime.month_end(frappe.datetime.add_months(frm.doc.from_date, 1));
			frm.set_value("to_date", end);
		}
	},
});
