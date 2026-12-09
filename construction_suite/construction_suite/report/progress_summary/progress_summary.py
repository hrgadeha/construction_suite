# Copyright (c) 2026, Hardik Gadesha and contributors
# For license information, please see license.txt

"""Progress Summary: one row per project for a period.

Only approved Daily Progress Reports count towards quantities, and only rows in the
project's progress unit (so lump-sum mobilisation is left out of % complete).
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Count, Max
from frappe.utils import add_days, flt, get_first_day_of_week, getdate, today


def execute(filters=None):
	filters = frappe._dict(filters or {})
	set_default_dates(filters)

	projects = get_projects(filters)
	if not projects:
		return get_columns(), [], None, None, []

	names = [project.name for project in projects]
	quantities = get_quantities(names, filters)
	activity = get_period_activity(names, filters)
	last_reports = get_last_reports(names)
	qa_holds = get_open_qa_holds(names)

	data = []
	for project in projects:
		qty = quantities.get(project.name, {})
		previous, this_period = flt(qty.get("previous")), flt(qty.get("this_period"))
		cumulative = previous + this_period
		contract = flt(project.custom_contract_qty)
		act = activity.get(project.name, {})
		data.append(
			{
				"project_code": project.custom_project_code or project.name,
				"project": project.name,
				"project_name": project.project_name,
				"project_type": project.project_type,
				"site_team": project.custom_site_team,
				"uom": project.custom_progress_uom,
				"contract_qty": contract,
				"previous_qty": previous,
				"this_period_qty": this_period,
				"cumulative_qty": cumulative,
				"percent_complete": flt(cumulative / contract * 100, 1) if contract else 0,
				"balance_qty": contract - cumulative if contract else None,
				"reports_in_period": act.get("reports", 0),
				"man_days": act.get("man_days", 0),
				"delay_hours": flt(act.get("delay_hours")),
				"open_qa_holds": qa_holds.get(project.name, 0),
				"last_report": last_reports.get(project.name),
				"status": project.status,
			}
		)

	return get_columns(), data, None, get_chart(data), get_summary(data)


def set_default_dates(filters):
	if not filters.from_date:
		filters.from_date = get_first_day_of_week(today(), as_str=True)
	if not filters.to_date:
		filters.to_date = add_days(filters.from_date, 6)
	filters.from_date, filters.to_date = getdate(filters.from_date), getdate(filters.to_date)


def get_projects(filters):
	conditions = {"status": ("!=", "Cancelled")}
	for key, field in (("project", "name"), ("project_type", "project_type"), ("company", "company")):
		if filters.get(key):
			conditions[field] = filters[key]
	if filters.get("contract_code"):
		conditions["custom_contract_code"] = filters.contract_code.strip().upper()
	if filters.get("site_team"):
		conditions["custom_site_team"] = ("like", f"%{filters.site_team}%")
	if not filters.get("project"):
		# only projects that are set up for site progress
		conditions["custom_progress_uom"] = ("is", "set")

	return frappe.get_list(
		"Project",
		filters=conditions,
		fields=[
			"name",
			"project_name",
			"project_type",
			"status",
			"custom_project_code",
			"custom_site_team",
			"custom_progress_uom",
			"custom_contract_qty",
		],
		order_by="custom_project_code asc, name asc",
	)


def get_quantities(projects, filters):
	DPR = frappe.qb.DocType("Daily Progress Report")
	Row = frappe.qb.DocType("Daily Progress Work Item")
	Task = frappe.qb.DocType("Task")
	Project = frappe.qb.DocType("Project")

	rows = (
		frappe.qb.from_(Row)
		.join(DPR)
		.on(Row.parent == DPR.name)
		.join(Task)
		.on(Row.task == Task.name)
		.join(Project)
		.on(DPR.project == Project.name)
		.select(DPR.project, DPR.report_date, Row.qty_today)
		.where(
			(DPR.docstatus == 1)
			& (Row.parenttype == "Daily Progress Report")
			& DPR.project.isin(projects)
			& (DPR.report_date <= filters.to_date)
			& (Task.custom_progress_uom == Project.custom_progress_uom)
		)
	).run(as_dict=True)

	out = {}
	for row in rows:
		bucket = out.setdefault(row.project, {"previous": 0, "this_period": 0})
		key = "previous" if getdate(row.report_date) < filters.from_date else "this_period"
		bucket[key] += flt(row.qty_today)
	return out


def get_period_activity(projects, filters):
	reports = frappe.get_all(
		"Daily Progress Report",
		filters={
			"project": ("in", projects),
			"docstatus": ("<", 2),
			"report_date": ("between", [filters.from_date, filters.to_date]),
		},
		fields=["project", "total_manpower", "total_delay_hours"],
	)
	out = {}
	for report in reports:
		bucket = out.setdefault(report.project, {"reports": 0, "man_days": 0, "delay_hours": 0})
		bucket["reports"] += 1
		bucket["man_days"] += report.total_manpower or 0
		bucket["delay_hours"] += flt(report.total_delay_hours)
	return out


def get_last_reports(projects):
	DPR = frappe.qb.DocType("Daily Progress Report")
	rows = (
		frappe.qb.from_(DPR)
		.select(DPR.project, Max(DPR.report_date).as_("last_report"))
		.where(DPR.project.isin(projects) & (DPR.docstatus < 2))
		.groupby(DPR.project)
	).run(as_dict=True)
	return {row.project: row.last_report for row in rows}


def get_open_qa_holds(projects):
	Task = frappe.qb.DocType("Task")
	rows = (
		frappe.qb.from_(Task)
		.select(Task.project, Count(Task.name).as_("count"))
		.where(Task.project.isin(projects) & (Task.status == "Pending Review"))
		.groupby(Task.project)
	).run(as_dict=True)
	return {row.project: row.count for row in rows}


def get_columns():
	return [
		{"fieldname": "project_code", "label": _("Project ID"), "fieldtype": "Data", "width": 150},
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Project", "width": 100},
		{"fieldname": "project_name", "label": _("Project Name"), "fieldtype": "Data", "width": 240},
		{"fieldname": "project_type", "label": _("Category"), "fieldtype": "Link", "options": "Project Type", "width": 130},
		{"fieldname": "site_team", "label": _("Team"), "fieldtype": "Data", "width": 110},
		{"fieldname": "uom", "label": _("Unit"), "fieldtype": "Link", "options": "UOM", "width": 80},
		{"fieldname": "contract_qty", "label": _("Contract"), "fieldtype": "Float", "width": 90},
		{"fieldname": "previous_qty", "label": _("Previous"), "fieldtype": "Float", "width": 90},
		{"fieldname": "this_period_qty", "label": _("This Period"), "fieldtype": "Float", "width": 100},
		{"fieldname": "cumulative_qty", "label": _("Cumulative"), "fieldtype": "Float", "width": 100},
		{"fieldname": "percent_complete", "label": _("% Complete"), "fieldtype": "Percent", "width": 110},
		{"fieldname": "balance_qty", "label": _("Balance"), "fieldtype": "Float", "width": 90},
		{"fieldname": "reports_in_period", "label": _("Reports"), "fieldtype": "Int", "width": 80},
		{"fieldname": "man_days", "label": _("Man-days"), "fieldtype": "Int", "width": 90},
		{"fieldname": "delay_hours", "label": _("Delay (hrs)"), "fieldtype": "Float", "width": 90},
		{"fieldname": "open_qa_holds", "label": _("QA Holds"), "fieldtype": "Int", "width": 85},
		{"fieldname": "last_report", "label": _("Last Report"), "fieldtype": "Date", "width": 105},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 90},
	]


def get_chart(data):
	if not data:
		return None
	return {
		"data": {
			"labels": [row["project_code"] for row in data],
			"datasets": [
				{"name": _("Previous"), "values": [row["previous_qty"] for row in data]},
				{"name": _("This Period"), "values": [row["this_period_qty"] for row in data]},
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"colors": ["#9fb3c8", "#0a2540"],
		"fieldtype": "Float",
	}


def get_summary(data):
	reported = sum(1 for row in data if row["reports_in_period"])
	return [
		{
			"label": _("Projects that reported this period"),
			"value": f"{reported} of {len(data)}",
			"datatype": "Data",
			"indicator": "Blue",
		},
		{
			"label": _("Delay hours this period"),
			"value": sum(row["delay_hours"] for row in data),
			"datatype": "Float",
			"indicator": "Orange",
		},
		{
			"label": _("Open QA holds"),
			"value": sum(row["open_qa_holds"] for row in data),
			"datatype": "Int",
			"indicator": "Red",
		},
		{
			"label": _("Man-days this period"),
			"value": sum(row["man_days"] for row in data),
			"datatype": "Int",
			"indicator": "Green",
		},
	]
