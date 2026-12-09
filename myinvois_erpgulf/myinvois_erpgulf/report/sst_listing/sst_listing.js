// Copyright (c) 2026, ERPGulf and contributors
// For license information, please see license.txt

frappe.query_reports["SST Listing"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.month_start(frappe.datetime.add_months(frappe.datetime.get_today(), -1)),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.month_end(frappe.datetime.get_today()),
			reqd: 1,
		},
		{
			fieldname: "transaction_type",
			label: __("Transactions"),
			fieldtype: "Select",
			options: "Sales\nPurchase",
			default: "Sales",
		},
		{
			fieldname: "sst_tax_code",
			label: __("SST Tax Code"),
			fieldtype: "MultiSelectList",
			get_data(txt) {
				const txn = frappe.query_report.get_filter_value("transaction_type") || "Sales";
				return frappe.db.get_link_options("SST Tax Code", txt, { transaction_type: txn });
			},
		},
	],

	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && data.bold) value = `<b>${value}</b>`;
		return value;
	},
};
