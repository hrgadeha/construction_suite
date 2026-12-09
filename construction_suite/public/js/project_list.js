// Copyright (c) 2026, Hardik Gadesha and contributors
// For license information, please see license.txt

// Keep ERPNext's Project list settings and add the contract grouping on top.
(() => {
	const settings = (frappe.listview_settings["Project"] = frappe.listview_settings["Project"] || {});
	const erpnext_onload = settings.onload;
	settings.onload = function (listview) {
		if (erpnext_onload) {
			erpnext_onload.call(this, listview);
		}
		listview.page.add_inner_button(__("Group by Contract Code"), () =>
			frappe.set_route("query-report", "Projects by Contract")
		);
	};
	settings.add_fields = [...new Set([...(settings.add_fields || []), "custom_contract_code", "custom_project_code"])];
})();
