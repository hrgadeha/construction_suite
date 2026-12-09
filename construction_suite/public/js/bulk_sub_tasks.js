// Copyright (c) 2026, Hardik Gadesha and contributors
// For license information, please see license.txt

// Loaded on the Task and Project forms (see doctype_js in hooks.py).
// `task` is a Task doc; on_done runs after the sub-tasks are created
function open_bulk_sub_task_dialog(task, on_done) {
	const dialog = new frappe.ui.Dialog({
		title: __("Add Sub-tasks in Bulk"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p class="text-muted small">${__(
					"Creates numbered sub-tasks under {0}, e.g. coring points C-01 to C-17. Each gets a WBS code and its share of the dates. Report progress against the sub-tasks; quantities roll up to this task and the project.",
					[frappe.utils.escape_html(task.subject)]
				)}</p>`,
			},
			{ fieldname: "prefix", fieldtype: "Data", label: __("Name Prefix"), default: "C-", reqd: 1 },
			{ fieldname: "start_no", fieldtype: "Int", label: __("Start From No."), default: 1, reqd: 1 },
			{ fieldname: "digits", fieldtype: "Int", label: __("Digits"), default: 2, reqd: 1 },
			{ fieldtype: "Column Break" },
			{ fieldname: "count", fieldtype: "Int", label: __("Number of Sub-tasks"), reqd: 1 },
			{ fieldname: "qty_each", fieldtype: "Float", label: __("Planned Qty Each"), default: 1, reqd: 1 },
			{
				fieldname: "uom",
				fieldtype: "Link",
				options: "UOM",
				label: __("Unit"),
				default: task.custom_progress_uom,
			},
			{ fieldtype: "Section Break" },
			{
				fieldname: "task_type",
				fieldtype: "Link",
				options: "Task Type",
				label: __("Obstruction Type"),
				default: task.type,
			},
			{
				fieldname: "casing_diameter",
				fieldtype: "Data",
				label: __("Casing Ø"),
				default: task.custom_casing_diameter,
			},
			{ fieldtype: "Column Break" },
			{
				fieldname: "start_date",
				fieldtype: "Date",
				label: __("Planned Start"),
				default: task.exp_start_date,
			},
			{
				fieldname: "end_date",
				fieldtype: "Date",
				label: __("Planned End"),
				default: task.exp_end_date,
				description: __("Dates are split evenly across the sub-tasks."),
			},
			{ fieldtype: "Section Break" },
			{ fieldname: "preview", fieldtype: "HTML" },
		],
		primary_action_label: __("Create"),
		primary_action(values) {
			frappe
				.call({
					method: "construction_suite.construction_suite.api.site_progress.create_sub_tasks",
					args: { parent_task: task.name, ...values },
					freeze: true,
					freeze_message: __("Creating sub-tasks..."),
				})
				.then(({ message }) => {
					dialog.hide();
					frappe.show_alert({
						message: __("{0} sub-tasks created", [(message || []).length]),
						indicator: "green",
					});
					on_done && on_done();
				});
		},
	});

	const render_preview = () => {
		const v = dialog.get_values(true) || {};
		const count = cint(v.count);
		if (!count) {
			dialog.fields_dict.preview.$wrapper.empty();
			return;
		}
		const name = (n) => `${v.prefix || ""}${String(cint(v.start_no) + n).padStart(cint(v.digits) || 2, "0")}`;
		dialog.fields_dict.preview.$wrapper.html(
			`<div class="text-muted small">${__("Will create")}: <b>${frappe.utils.escape_html(name(0))}</b> … <b>${frappe.utils.escape_html(
				name(count - 1)
			)}</b> (${count} × ${flt(v.qty_each)} ${frappe.utils.escape_html(v.uom || "")})</div>`
		);
	};
	["prefix", "start_no", "digits", "count", "qty_each", "uom"].forEach((fieldname) => {
		dialog.fields_dict[fieldname].df.onchange = render_preview;
	});
	dialog.show();
}
