// Copyright (c) 2026, Hardik Gadesha and contributors
// For license information, please see license.txt

frappe.ui.form.on("Task", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.is_template || !frm.doc.project) {
			return;
		}
		if (!["Completed", "Cancelled"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Add Sub-tasks in Bulk"), () =>
				open_bulk_sub_task_dialog(frm.doc, () => frm.reload_doc())
			);
		}
		frm.add_custom_button(
			__("Daily Progress Report"),
			() => frappe.new_doc("Daily Progress Report", { project: frm.doc.project }),
			__("Create")
		);
	},
});
