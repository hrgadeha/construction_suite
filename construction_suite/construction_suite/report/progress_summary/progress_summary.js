// Copyright (c) 2026, Hardik Gadesha and contributors
// For license information, please see license.txt

frappe.query_reports["Progress Summary"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From"),
			fieldtype: "Date",
			default: frappe.datetime.week_start(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To"),
			fieldtype: "Date",
			default: frappe.datetime.week_end(),
			reqd: 1,
		},
		{
			fieldname: "project_type",
			label: __("Work Category"),
			fieldtype: "Link",
			options: "Project Type",
		},
		{ fieldname: "site_team", label: __("Site Team"), fieldtype: "Data" },
		{ fieldname: "contract_code", label: __("Project / Contract Code"), fieldtype: "Data" },
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
	],

	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) {
			return value;
		}
		if (column.fieldname === "percent_complete") {
			const pct = Math.min(flt(data.percent_complete), 100);
			const color = flt(data.percent_complete) >= 100 ? "var(--green-500)" : "var(--blue-600)";
			return `<div style="display:flex;align-items:center;gap:6px">
				<div style="flex:1;height:6px;background:var(--gray-200);border-radius:3px">
					<div style="width:${pct}%;height:6px;background:${color};border-radius:3px"></div>
				</div><span>${flt(data.percent_complete, 1)}%</span></div>`;
		}
		if (column.fieldname === "balance_qty" && flt(data.balance_qty) < 0) {
			return `<span style="color:var(--red-600)">${value}</span>`;
		}
		if (column.fieldname === "open_qa_holds" && cint(data.open_qa_holds)) {
			return `<span style="color:var(--red-600);font-weight:600">${value}</span>`;
		}
		return value;
	},

	onload(report) {
		report.page.add_inner_button(__("Print Weekly Update"), () =>
			report.print_report({ orientation: "Landscape" })
		);
	},

	// the Project form's "Print Weekly Update" opens this report and asks for the print once data is in
	after_datatable_render() {
		if (sessionStorage.getItem("progress_summary_print") !== "1") {
			return;
		}
		sessionStorage.removeItem("progress_summary_print");
		setTimeout(() => frappe.query_report.print_report({ orientation: "Landscape" }), 300);
	},
};
