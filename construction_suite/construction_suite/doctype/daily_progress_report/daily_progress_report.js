// Copyright (c) 2026, Hardik Gadesha and contributors
// For license information, please see license.txt

const DPR_MACHINERY_GROUP = "Machinery";
const DPR_MANPOWER_GROUP = "Manpower";

frappe.ui.form.on("Daily Progress Report", {
	setup(frm) {
		frm.set_query("project", () => ({ filters: { status: ["not in", ["Cancelled"]] } }));
		frm.set_query("task", "work_items", (doc) => ({
			filters: { project: doc.project, is_group: 0, is_template: 0 },
		}));
		frm.set_query("task", "photos", (doc) => ({ filters: { project: doc.project, is_group: 0 } }));
		frm.set_query("trade", "manpower", () => ({
			filters: { item_group: ["descendants of (inclusive)", DPR_MANPOWER_GROUP] },
		}));
		frm.set_query("item", "machinery", () => ({
			filters: { item_group: ["descendants of (inclusive)", DPR_MACHINERY_GROUP] },
		}));
		frm.set_query("rt_machine", () => ({
			filters: { item_group: ["descendants of (inclusive)", DPR_MACHINERY_GROUP] },
		}));
	},

	refresh(frm) {
		set_location_options(frm);
		if (!frm.is_new() && frm.doc.project) {
			frm.add_custom_button(__("Project"), () => frappe.set_route("Form", "Project", frm.doc.project), __("View"));
			frm.add_custom_button(
				__("Progress Summary"),
				() => frappe.set_route("query-report", "Progress Summary", { project: frm.doc.project }),
				__("View")
			);
		}
	},

	project(frm) {
		if (!frm.doc.project) {
			return;
		}
		frappe
			.call({
				method: "construction_suite.construction_suite.doctype.daily_progress_report.daily_progress_report.get_report_defaults",
				args: { project: frm.doc.project, report_date: frm.doc.report_date },
			})
			.then(({ message }) => {
				if (!message) {
					return;
				}
				frm.__zones = message.zones || [];
				set_location_options(frm);

				if (!(frm.doc.manpower || []).length) {
					(message.manpower || []).forEach((row) => frm.add_child("manpower", row));
				}
				if (!(frm.doc.machinery || []).length) {
					(message.machinery || []).forEach((row) => frm.add_child("machinery", row));
				}
				frm.refresh_fields();
				update_dpr_totals(frm);

				if (message.previous_target) {
					frm.dashboard.set_headline(
						`${__("Target from the last report")}: ${frappe.utils.escape_html(message.previous_target)}`
					);
				}
			});
	},
});

frappe.ui.form.on("Daily Progress Work Item", {
	task(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.task) {
			return;
		}
		frappe.db.get_value("Task", row.task, "custom_location").then(({ message }) => {
			if (message && message.custom_location && !row.location) {
				frappe.model.set_value(cdt, cdn, "location", message.custom_location);
			}
		});
	},
	qty_today(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		row.cumulative_qty = flt(row.previous_qty) + flt(row.qty_today);
		row.percent_of_task = row.planned_qty ? flt((row.cumulative_qty / row.planned_qty) * 100, 2) : 0;
		frm.refresh_field("work_items");
		update_dpr_totals(frm);
	},
	work_items_remove: update_dpr_totals,
});

frappe.ui.form.on("Daily Progress Manpower", {
	nos: update_dpr_totals,
	manpower_remove: update_dpr_totals,
});

frappe.ui.form.on("Daily Progress Delay", {
	hours: update_dpr_totals,
	delays_remove: update_dpr_totals,
});

function update_dpr_totals(frm) {
	const sum = (rows, field) => (rows || []).reduce((total, row) => total + flt(row[field]), 0);
	frm.set_value("total_qty_today", sum(frm.doc.work_items, "qty_today"));
	frm.set_value("total_manpower", sum(frm.doc.manpower, "nos"));
	frm.set_value("total_delay_hours", sum(frm.doc.delays, "hours"));
}

function set_location_options(frm) {
	const apply = (zones) => {
		frm.fields_dict.work_items.grid.update_docfield_property("location", "options", zones || []);
	};
	if (frm.__zones) {
		apply(frm.__zones);
		return;
	}
	if (!frm.doc.project) {
		return;
	}
	frappe.db.get_value("Project", frm.doc.project, "custom_zones").then(({ message }) => {
		frm.__zones = ((message && message.custom_zones) || "")
			.split("\n")
			.map((zone) => zone.trim())
			.filter(Boolean);
		apply(frm.__zones);
	});
}
