# Copyright (c) 2026, Hardik Gadesha and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate, now_datetime

from construction_suite.construction_suite.api.site_progress import (
	get_approved_qty,
	get_wbs_prefix,
	recalculate_tasks,
)


class DailyProgressReport(Document):
	def autoname(self):
		prefix = get_wbs_prefix(self.project) or "DPR"
		self.name = f"DPR-{prefix}-{getdate(self.report_date).strftime('%Y%m%d')}"

	def validate(self):
		self.validate_one_report_per_day()
		self.validate_work_items()
		self.set_totals()

	def validate_one_report_per_day(self):
		existing = frappe.db.get_value(
			"Daily Progress Report",
			{
				"project": self.project,
				"report_date": self.report_date,
				"docstatus": ("<", 2),
				"name": ("!=", self.name),
			},
		)
		if existing:
			frappe.throw(
				_("{0} already has a report for {1}: {2}. Add the work to that report instead.").format(
					frappe.bold(self.project),
					frappe.format(self.report_date, {"fieldtype": "Date"}),
					frappe.get_desk_link("Daily Progress Report", existing),
				)
			)

	def validate_work_items(self):
		seen = set()
		for row in self.work_items:
			task = frappe.db.get_value(
				"Task",
				row.task,
				["project", "is_group", "subject", "custom_wbs_code", "custom_progress_uom", "custom_planned_qty"],
				as_dict=True,
			)
			if not task or task.project != self.project:
				frappe.throw(_("Row {0}: Task {1} does not belong to project {2}.").format(row.idx, row.task, self.project))
			if task.is_group:
				frappe.throw(
					_("Row {0}: {1} is a group task. Report against its sub-tasks (e.g. the coring point).").format(
						row.idx, frappe.bold(task.subject)
					)
				)
			if row.task in seen:
				frappe.throw(_("Row {0}: {1} is entered twice.").format(row.idx, frappe.bold(task.subject)))
			seen.add(row.task)

			row.wbs_code = task.custom_wbs_code
			row.item = task.subject
			row.uom = task.custom_progress_uom
			row.planned_qty = flt(task.custom_planned_qty)
			row.previous_qty = get_approved_qty(row.task, before_date=self.report_date)
			row.cumulative_qty = flt(row.previous_qty) + flt(row.qty_today)
			row.percent_of_task = flt(row.cumulative_qty / row.planned_qty * 100, 2) if row.planned_qty else 0

			if row.planned_qty and row.cumulative_qty > row.planned_qty:
				frappe.msgprint(
					_("Row {0}: cumulative {1} is more than the planned {2} for {3}.").format(
						row.idx, flt(row.cumulative_qty), flt(row.planned_qty), frappe.bold(task.subject)
					),
					indicator="orange",
					alert=True,
				)

	def set_totals(self):
		self.total_qty_today = sum(flt(row.qty_today) for row in self.work_items)
		self.total_manpower = sum(cint(row.nos) for row in self.manpower)
		self.total_delay_hours = sum(flt(row.hours) for row in self.delays)

	def on_submit(self):
		self.db_set({"checked_by": frappe.session.user, "checked_on": now_datetime()})
		recalculate_tasks([row.task for row in self.work_items])

	def on_cancel(self):
		recalculate_tasks([row.task for row in self.work_items])


@frappe.whitelist()
def get_report_defaults(project, report_date=None):
	"""Values a new report starts from: the project's zones, open sub-tasks and yesterday's crew."""
	frappe.has_permission("Project", "read", doc=project, throw=True)

	zones = frappe.db.get_value("Project", project, "custom_zones") or ""
	open_tasks = frappe.get_all(
		"Task",
		filters={"project": project, "is_group": 0, "status": ("not in", ["Completed", "Cancelled", "Template"])},
		fields=["name", "subject", "custom_wbs_code", "status"],
		order_by="custom_wbs_code asc",
	)

	previous = frappe.get_all(
		"Daily Progress Report",
		filters={"project": project, "docstatus": ("<", 2), "report_date": ("<", report_date or frappe.utils.today())},
		order_by="report_date desc",
		limit=1,
		pluck="name",
	)
	previous_doc = frappe.get_doc("Daily Progress Report", previous[0]) if previous else None

	return {
		"zones": [zone.strip() for zone in zones.splitlines() if zone.strip()],
		"open_tasks": open_tasks,
		"manpower": [{"trade": r.trade, "nos": r.nos} for r in previous_doc.manpower] if previous_doc else [],
		"machinery": [{"item": r.item} for r in previous_doc.machinery] if previous_doc else [],
		"previous_target": previous_doc.next_target if previous_doc else None,
	}
