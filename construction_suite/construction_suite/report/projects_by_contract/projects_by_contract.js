// Copyright (c) 2026, Hardik Gadesha and contributors
// For license information, please see license.txt

frappe.query_reports["Projects by Contract"] = {
	tree: true,
	name_field: "name",
	parent_field: "parent",
	initial_depth: 1,
	filters: [
		{ fieldname: "project_type", label: __("Work Category"), fieldtype: "Link", options: "Project Type" },
		{ fieldname: "site_team", label: __("Site Team"), fieldtype: "Data" },
		{ fieldname: "contract_code", label: __("Project / Contract Code"), fieldtype: "Data" },
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: ["", "Open", "Completed", "On hold", "Cancelled"],
		},
		{ fieldname: "include_cancelled", label: __("Include Cancelled"), fieldtype: "Check" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && data.is_group && column.fieldname === "project_code") {
			return `<b>${value}</b>`;
		}
		if (data && !data.is_group && column.fieldname === "project_code") {
			return `<a href="/app/project/${encodeURIComponent(data.project)}"><span style="font-family:var(--font-family-monospace,monospace)">${value}</span></a>`;
		}
		return value;
	},
	onload(report) {
		report.page.add_inner_button(__("+ Add Project"), () => frappe.new_doc("Project"));
	},
};
