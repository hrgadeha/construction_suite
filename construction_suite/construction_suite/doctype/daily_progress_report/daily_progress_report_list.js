// Copyright (c) 2026, Hardik Gadesha and contributors
// For license information, please see license.txt

frappe.listview_settings["Daily Progress Report"] = {
	add_fields: ["workflow_state", "project_code", "total_qty_today", "total_delay_hours"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const colors = {
			Draft: "gray",
			"Pending Approval": "orange",
			Returned: "red",
			Approved: "green",
			Cancelled: "red",
		};
		const state = doc.workflow_state || (doc.docstatus === 1 ? "Approved" : "Draft");
		return [__(state), colors[state] || "gray", `workflow_state,=,${state}`];
	},
};
