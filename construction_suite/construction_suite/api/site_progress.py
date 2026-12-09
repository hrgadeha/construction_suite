# Copyright (c) 2026, Hardik Gadesha and contributors
# For license information, please see license.txt

"""Site progress on top of core Project / Task.

- Project ID (contract code + package) and WBS codes on tasks.
- Task quantities: planned qty is the core Task Weight and done qty drives core progress,
  so the core "Task Weight" % complete method gives done ÷ contract quantity.
- Approved Daily Progress Reports roll up into tasks, group tasks and the project.
"""

import re

import frappe
from frappe import _
from frappe.query_builder.functions import Max, Min
from frappe.utils import add_days, cint, date_diff, flt, getdate

CLOSED_TASK_STATUSES = ("Completed", "Cancelled")
SITE_ROLES_WITH_FULL_ACCESS = ("Projects Manager", "System Manager")


# ---------------------------------------------------------------- Project


def validate_project(doc, method=None):
	contract_code = (doc.get("custom_contract_code") or "").strip().upper()
	package = (doc.get("custom_package") or "").strip().upper()
	doc.custom_contract_code = contract_code or None
	doc.custom_package = package or None
	# no contract code yet: no Project ID (package alone, e.g. the MAIN default, is not an ID)
	doc.custom_project_code = "-".join(part for part in (contract_code, package) if part) if contract_code else None

	if doc.custom_project_code:
		duplicate = frappe.db.get_value(
			"Project", {"custom_project_code": doc.custom_project_code, "name": ("!=", doc.name)}
		)
		if duplicate:
			frappe.throw(
				_("Project ID {0} is already used by {1}. Change the Contract Code or Package.").format(
					frappe.bold(doc.custom_project_code), frappe.get_desk_link("Project", duplicate)
				)
			)


def on_update_project(doc, method=None):
	if doc.has_value_changed("custom_project_code"):
		rename_wbs_prefix(doc)
	sync_site_team_permissions(doc)


def get_wbs_prefix(project):
	if not project:
		return None
	return frappe.db.get_value("Project", project, "custom_project_code") or project


def rename_wbs_prefix(project_doc):
	prefix = project_doc.custom_project_code or project_doc.name
	tasks = frappe.get_all(
		"Task",
		filters={"project": project_doc.name, "custom_wbs_code": ("is", "set")},
		fields=["name", "custom_wbs_code"],
	)
	for task in tasks:
		suffix = task.custom_wbs_code.rsplit("-", 1)[-1]
		frappe.db.set_value("Task", task.name, "custom_wbs_code", f"{prefix}-{suffix}", update_modified=False)


def sync_site_team_permissions(doc):
	"""Give site team users a User Permission on this project so they see only their own sites.

	Users holding Projects Manager / System Manager are left unrestricted.
	"""
	users = {doc.get("custom_site_supervisor"), doc.get("custom_project_engineer"), doc.get("custom_project_manager")}
	users |= {row.user for row in doc.get("users") or []}
	users.discard(None)
	users.discard("Administrator")

	for user in users:
		if not frappe.db.get_value("User", user, "enabled"):
			continue
		if set(frappe.get_roles(user)) & set(SITE_ROLES_WITH_FULL_ACCESS):
			continue
		if frappe.db.exists("User Permission", {"user": user, "allow": "Project", "for_value": doc.name}):
			continue
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": "Project",
				"for_value": doc.name,
				"apply_to_all_doctypes": 1,
			}
		).insert(ignore_permissions=True)


# ---------------------------------------------------------------- Task


def validate_task(doc, method=None):
	if doc.get("is_template"):
		return

	if doc.project and (
		not doc.get("custom_wbs_code") or doc.has_value_changed("parent_task") or doc.has_value_changed("project")
	):
		doc.custom_wbs_code = get_next_wbs_code(doc)

	planned = flt(doc.get("custom_planned_qty"))
	if doc.is_group:
		# children carry the quantity; a weighted group would count it twice
		doc.task_weight = 0
	elif planned:
		doc.task_weight = planned

	if planned and doc.status not in CLOSED_TASK_STATUSES:
		doc.progress = min(100, flt(flt(doc.get("custom_done_qty")) / planned * 100, 2))


def on_update_task(doc, method=None):
	if doc.project and not doc.get("is_template"):
		set_project_actual_dates(doc.project)


def set_project_actual_dates(project):
	"""Core fills Project actual dates from Timesheets on every task save; site work uses approved reports."""
	DPR = frappe.qb.DocType("Daily Progress Report")
	first, last = (
		frappe.qb.from_(DPR)
		.select(Min(DPR.report_date), Max(DPR.report_date))
		.where((DPR.project == project) & (DPR.docstatus == 1))
	).run()[0]
	frappe.db.set_value(
		"Project", project, {"actual_start_date": first, "actual_end_date": last}, update_modified=False
	)


def get_next_wbs_code(doc):
	parent_wbs = frappe.db.get_value("Task", doc.parent_task, "custom_wbs_code") if doc.parent_task else None

	if parent_wbs:
		siblings = frappe.get_all(
			"Task",
			filters={"parent_task": doc.parent_task, "name": ("!=", doc.name), "custom_wbs_code": ("like", f"{parent_wbs}.%")},
			pluck="custom_wbs_code",
		)
		return f"{parent_wbs}.{max_suffix(siblings, '.') + 1:02d}"

	prefix = get_wbs_prefix(doc.project)
	siblings = frappe.get_all(
		"Task",
		filters={
			"project": doc.project,
			"name": ("!=", doc.name),
			"custom_wbs_code": ("like", f"{prefix}-%"),
		},
		pluck="custom_wbs_code",
	)
	# root codes only: PREFIX-NN, not PREFIX-NN.MM
	roots = [code for code in siblings if "." not in code[len(prefix) + 1 :]]
	return f"{prefix}-{max_suffix(roots, '-') + 1:02d}"


def max_suffix(codes, separator):
	numbers = [cint(code.rsplit(separator, 1)[-1]) for code in codes if code]
	return max(numbers or [0])


@frappe.whitelist()
def create_sub_tasks(
	parent_task,
	count,
	prefix="C-",
	start_no=1,
	digits=2,
	qty_each=1,
	uom=None,
	task_type=None,
	casing_diameter=None,
	start_date=None,
	end_date=None,
):
	"""Create numbered sub-tasks (e.g. coring points C-01…C-17) under a task, spreading the dates."""
	parent = frappe.get_doc("Task", parent_task)
	parent.check_permission("write")
	frappe.has_permission("Task", "create", throw=True)

	count, start_no, digits, qty_each = cint(count), cint(start_no) or 1, cint(digits) or 2, flt(qty_each)
	if count < 1 or count > 500:
		frappe.throw(_("Number of sub-tasks must be between 1 and 500."))

	start_date = getdate(start_date) if start_date else None
	end_date = getdate(end_date) if end_date else None
	if start_date and end_date and end_date < start_date:
		frappe.throw(_("End Date cannot be before Start Date."))

	uom = uom or parent.get("custom_progress_uom") or frappe.db.get_value("Project", parent.project, "custom_progress_uom")

	if not parent.is_group:
		parent.is_group = 1
		if not flt(parent.get("custom_planned_qty")):
			parent.custom_planned_qty = count * qty_each
		if not parent.get("custom_progress_uom"):
			parent.custom_progress_uom = uom
		parent.save()

	created = []
	for index in range(count):
		point_start, point_end = split_dates(start_date, end_date, index, count)
		task = frappe.get_doc(
			{
				"doctype": "Task",
				"subject": f"{prefix}{start_no + index:0{digits}d}",
				"project": parent.project,
				"parent_task": parent.name,
				"company": parent.company,
				"type": task_type or parent.type,
				"custom_progress_uom": uom,
				"custom_planned_qty": qty_each,
				"task_weight": qty_each,
				"custom_casing_diameter": casing_diameter or parent.get("custom_casing_diameter"),
				"exp_start_date": point_start,
				"exp_end_date": point_end,
			}
		)
		task.insert()
		created.append(task.name)

	return created


def split_dates(start_date, end_date, index, count):
	if not (start_date and end_date):
		return None, None
	days = date_diff(end_date, start_date) + 1
	point_start = add_days(start_date, int(index * days / count))
	point_end = add_days(start_date, max(int((index + 1) * days / count) - 1, int(index * days / count)))
	return point_start, min(getdate(point_end), end_date)


# ---------------------------------------------------------------- roll-up from Daily Progress Reports


def get_approved_rows(task, before_date=None):
	DPR = frappe.qb.DocType("Daily Progress Report")
	Row = frappe.qb.DocType("Daily Progress Work Item")
	query = (
		frappe.qb.from_(Row)
		.join(DPR)
		.on(Row.parent == DPR.name)
		.select(DPR.name, DPR.report_date, Row.qty_today, Row.item_status)
		.where((DPR.docstatus == 1) & (Row.parenttype == "Daily Progress Report") & (Row.task == task))
		.orderby(DPR.report_date)
		.orderby(DPR.creation)
		.orderby(Row.idx)
	)
	if before_date:
		query = query.where(DPR.report_date < before_date)
	return query.run(as_dict=True)


def get_approved_qty(task, before_date=None):
	return sum(flt(row.qty_today) for row in get_approved_rows(task, before_date))


def recalculate_tasks(task_names):
	parents = set()
	for task_name in sorted(set(task_names)):
		if not frappe.db.exists("Task", task_name):
			continue
		task = recalculate_task(task_name)
		if task.parent_task:
			parents.add(task.parent_task)

	for parent in parents:
		recalculate_group_task(parent)


def recalculate_task(task_name):
	task = frappe.get_doc("Task", task_name)
	rows = get_approved_rows(task_name)
	done = sum(flt(row.qty_today) for row in rows)
	planned = flt(task.get("custom_planned_qty"))
	last_status = rows[-1].item_status if rows else None
	worked_dates = [row.report_date for row in rows if flt(row.qty_today) or row.item_status != "In Progress"]

	task.custom_done_qty = done
	task.act_start_date = worked_dates[0] if worked_dates else None

	if task.status != "Cancelled":
		if last_status == "QA Hold":
			status = "Pending Review"
		elif last_status == "Completed" or (planned and done >= planned):
			status = "Completed"
		elif rows:
			status = "Working"
		else:
			status = "Open"

		if status == "Completed":
			task.completed_on = rows[-1].report_date if rows else None
			task.act_end_date = rows[-1].report_date if rows else None
		else:
			task.act_end_date = None
		task.status = status

	task.flags.ignore_permissions = True
	task.save()
	return task


def recalculate_group_task(task_name):
	task = frappe.get_doc("Task", task_name)
	children = frappe.get_all(
		"Task",
		filters={"parent_task": task_name},
		fields=["status", "custom_done_qty", "act_start_date", "act_end_date"],
	)
	if not children:
		return

	task.custom_done_qty = sum(flt(child.custom_done_qty) for child in children)
	starts = [child.act_start_date for child in children if child.act_start_date]
	task.act_start_date = min(starts) if starts else None

	if task.status != "Cancelled":
		if all(child.status in CLOSED_TASK_STATUSES for child in children):
			task.status = "Completed"
			ends = [child.act_end_date for child in children if child.act_end_date]
			task.act_end_date = max(ends) if ends else None
			task.completed_on = task.act_end_date
		elif any(child.status in ("Working", "Pending Review", "Completed") for child in children):
			task.status = "Working"
			task.act_end_date = None
		else:
			task.status = "Open"
			task.act_end_date = None

	task.flags.ignore_permissions = True
	task.save()


# ---------------------------------------------------------------- Project › Site Progress tab


@frappe.whitelist()
def get_project_site_overview(project):
	frappe.has_permission("Project", "read", doc=project, throw=True)
	doc = frappe.get_doc("Project", project)
	today_date = getdate(frappe.utils.today())
	uom = doc.get("custom_progress_uom")

	leaf_tasks = frappe.get_all(
		"Task",
		filters={"project": project, "is_group": 0, "is_template": 0, "status": ("!=", "Cancelled")},
		fields=[
			"name",
			"subject",
			"status",
			"custom_wbs_code",
			"custom_progress_uom",
			"custom_planned_qty",
			"custom_done_qty",
			"exp_start_date",
			"exp_end_date",
			"parent_task",
		],
		order_by="custom_wbs_code asc",
	)
	qty_tasks = [t for t in leaf_tasks if uom and t.custom_progress_uom == uom and flt(t.custom_planned_qty)]
	contract_qty = flt(doc.get("custom_contract_qty")) or sum(flt(t.custom_planned_qty) for t in qty_tasks)
	done_qty = sum(flt(t.custom_done_qty) for t in qty_tasks)
	planned_today = planned_qty_on(qty_tasks, today_date)

	reports = frappe.get_all(
		"Daily Progress Report",
		filters={"project": project, "docstatus": ("<", 2)},
		fields=["name", "report_date", "workflow_state", "docstatus", "total_manpower", "total_delay_hours", "total_qty_today"],
		order_by="report_date desc",
	)
	latest = frappe.get_doc("Daily Progress Report", reports[0].name) if reports else None

	week_start = getdate(frappe.utils.get_first_day_of_week(today_date))
	week_reports = [r for r in reports if getdate(r.report_date) >= week_start]
	week_days = sum(1 for i in range(date_diff(today_date, week_start) + 1) if add_days(week_start, i).weekday() != 6)

	return {
		"project": {
			"name": doc.name,
			"project_code": doc.get("custom_project_code") or doc.name,
			"project_name": doc.project_name,
			"status": doc.status,
			"project_type": doc.project_type,
			"work_sub_type": doc.get("custom_work_sub_type"),
			"obstructions": [row.task_type for row in doc.get("custom_obstruction_types") or []],
			"customer": doc.customer,
			"site_team": doc.get("custom_site_team"),
			"site_supervisor": doc.get("custom_site_supervisor"),
			"project_engineer": doc.get("custom_project_engineer"),
			"uom": uom,
			"expected_start_date": doc.expected_start_date,
			"expected_end_date": doc.expected_end_date,
			"percent_complete": flt(doc.percent_complete, 1),
		},
		"kpis": {
			"contract_qty": contract_qty,
			"done_qty": done_qty,
			"remaining_qty": max(contract_qty - done_qty, 0),
			"percent_by_qty": flt(done_qty / contract_qty * 100, 1) if contract_qty else 0,
			"planned_by_today": flt(planned_today, 1),
			"against_plan": flt(done_qty - planned_today, 1),
			"elapsed_days": max(min(date_diff(today_date, doc.expected_start_date) + 1, date_diff(doc.expected_end_date, doc.expected_start_date) + 1), 0)
			if doc.expected_start_date and doc.expected_end_date
			else None,
			"total_days": date_diff(doc.expected_end_date, doc.expected_start_date) + 1
			if doc.expected_start_date and doc.expected_end_date
			else None,
			"open_qa_holds": sum(1 for t in leaf_tasks if t.status == "Pending Review"),
			"qa_hold_points": [
				{"subject": t.subject, "since": get_qa_hold_since(t.name)}
				for t in leaf_tasks
				if t.status == "Pending Review"
			],
		},
		"last_report": {
			"name": reports[0].name,
			"report_date": reports[0].report_date,
			"state": reports[0].workflow_state or ("Approved" if reports[0].docstatus == 1 else "Draft"),
		}
		if reports
		else None,
		"chart": get_progress_chart(doc, qty_tasks, today_date),
		"points": get_points(leaf_tasks, qty_tasks, latest.next_target if latest else None),
		"wbs": get_wbs_rows(project),
		"attention": get_attention_items(doc, leaf_tasks, reports, today_date),
		"latest_report": summarise_report(latest) if latest else None,
		"this_week": {
			"qty": sum(flt(r.total_qty_today) for r in week_reports if r.docstatus == 1),
			"man_days": sum(r.total_manpower or 0 for r in week_reports),
			"reports": len(week_reports),
			"working_days": week_days,
		},
		"other_packages": frappe.get_all(
			"Project",
			filters={
				"custom_contract_code": doc.get("custom_contract_code"),
				"name": ("!=", doc.name),
				"status": ("!=", "Cancelled"),
			},
			fields=["name", "project_name", "custom_project_code", "percent_complete", "status"],
		)
		if doc.get("custom_contract_code")
		else [],
		"costing": {
			"contract_value": frappe.db.get_value("Sales Order", doc.sales_order, "base_grand_total") if doc.sales_order else None,
			"estimated_costing": doc.estimated_costing,
			"billed": doc.total_billed_amount,
			"cost_to_date": flt(doc.total_purchase_cost) + flt(doc.total_consumed_material_cost),
			"currency": frappe.get_cached_value("Company", doc.company, "default_currency") if doc.company else None,
		},
	}


def planned_qty_on(tasks, on_date):
	"""Planned cumulative quantity on a date, spreading each task evenly over its planned days."""
	total = 0
	for task in tasks:
		if not (task.exp_start_date and task.exp_end_date):
			continue
		start, end = getdate(task.exp_start_date), getdate(task.exp_end_date)
		if on_date >= end:
			total += flt(task.custom_planned_qty)
		elif on_date >= start:
			total += flt(task.custom_planned_qty) * (date_diff(on_date, start) + 1) / (date_diff(end, start) + 1)
	return total


def get_progress_chart(doc, qty_tasks, today_date):
	if not (doc.expected_start_date and doc.expected_end_date):
		return None
	start, end = getdate(doc.expected_start_date), getdate(doc.expected_end_date)

	DPR = frappe.qb.DocType("Daily Progress Report")
	Row = frappe.qb.DocType("Daily Progress Work Item")
	task_names = [t.name for t in qty_tasks] or [""]
	rows = (
		frappe.qb.from_(Row)
		.join(DPR)
		.on(Row.parent == DPR.name)
		.select(DPR.report_date, Row.qty_today)
		.where((DPR.docstatus == 1) & (DPR.project == doc.name) & Row.task.isin(task_names))
	).run(as_dict=True)

	points, current = [], start
	while current < end:
		points.append(current)
		current = add_days(current, 7)
	points.append(end)

	labels, planned, actual = [], [], []
	for point in points:
		labels.append(frappe.utils.formatdate(point, "dd MMM"))
		planned.append(flt(planned_qty_on(qty_tasks, point), 2))
		actual.append(
			flt(sum(flt(r.qty_today) for r in rows if getdate(r.report_date) <= point), 2) if point <= today_date else None
		)

	# today's actual, so the line ends on the latest figure
	today_index = next((i for i, point in enumerate(points) if point > today_date), None)
	if today_index is not None and start <= today_date:
		labels.insert(today_index, frappe.utils.formatdate(today_date, "dd MMM"))
		planned.insert(today_index, flt(planned_qty_on(qty_tasks, today_date), 2))
		actual.insert(today_index, flt(sum(flt(r.qty_today) for r in rows), 2))

	return {"labels": labels, "planned": planned, "actual": actual, "today_label": frappe.utils.formatdate(today_date, "dd MMM")}


def get_points(leaf_tasks, qty_tasks, target_text=None):
	"""Coring point grid. "target" = named in the latest report's look-ahead, else the next open point."""
	# the grid is for sub-tasks (coring points); fall back to all quantity tasks
	points = [t for t in qty_tasks if t.parent_task] or qty_tasks
	targets = {
		t.name
		for t in points
		if target_text and re.search(rf"(?<![\w-]){re.escape(t.subject)}(?![\w-])", target_text, re.IGNORECASE)
	}
	out = []
	for task in points:
		state = {
			"Completed": "done",
			"Pending Review": "qa_hold",
			"Working": "working",
			"Overdue": "working",
		}.get(task.status, "open")
		if state in ("open", "working") and task.name in targets:
			state = "target"
		out.append(
			{
				"name": task.name,
				"subject": task.subject,
				"wbs_code": task.custom_wbs_code,
				"state": state,
				"done": flt(task.custom_done_qty),
				"planned": flt(task.custom_planned_qty),
			}
		)
	if not any(p["state"] == "target" for p in out):
		first_open = next((p for p in out if p["state"] == "open"), None)
		if first_open:
			first_open["state"] = "target"
	return out


def get_qa_hold_since(task):
	return frappe.db.sql(
		"""select max(d.report_date) from `tabDaily Progress Work Item` r
		join `tabDaily Progress Report` d on d.name = r.parent
		where r.task = %s and r.item_status = 'QA Hold' and d.docstatus = 1""",
		task,
	)[0][0]


def get_wbs_rows(project):
	"""Every task of the project in WBS order, for the Tasks (WBS) table."""
	return frappe.get_all(
		"Task",
		filters={"project": project, "is_template": 0},
		fields=[
			"name",
			"subject",
			"custom_wbs_code",
			"is_group",
			"parent_task",
			"type",
			"custom_casing_diameter",
			"custom_progress_uom",
			"custom_planned_qty",
			"custom_done_qty",
			"progress",
			"status",
			"exp_start_date",
			"exp_end_date",
		],
		order_by="custom_wbs_code asc, creation asc",
	)


def get_attention_items(doc, leaf_tasks, reports, today_date):
	items = []
	for task in leaf_tasks:
		if task.status != "Pending Review":
			continue
		since = get_qa_hold_since(task.name)
		items.append(
			{
				"item": task.subject,
				"doctype": "Task",
				"name": task.name,
				"tag": "QA hold",
				"tag_color": "red",
				"reason": _("waiting for inspection"),
				"since": since,
				"owner": doc.get("custom_project_engineer"),
			}
		)

	for report in reports:
		if report.docstatus == 0:
			items.append(
				{
					"item": _("Daily report {0}").format(frappe.utils.formatdate(report.report_date, "dd MMM")),
					"doctype": "Daily Progress Report",
					"name": report.name,
					"tag": report.workflow_state or "Draft",
					"tag_color": "red" if report.workflow_state == "Returned" else "orange",
					"reason": _("not approved"),
					"since": report.report_date,
					"owner": doc.get("custom_project_engineer")
					if report.workflow_state == "Pending Approval"
					else doc.get("custom_site_supervisor"),
				}
			)

	undated = [t for t in leaf_tasks if not (t.exp_start_date and t.exp_end_date) and t.status != "Completed"]
	if undated:
		label = undated[0].subject if len(undated) == 1 else f"{undated[0].subject} … {undated[-1].subject}"
		items.append(
			{
				"item": label,
				"tag": _("No planned date"),
				"tag_color": "gray",
				"reason": _("{0} task(s) need dates for the plan line").format(len(undated)),
				"since": None,
				"owner": doc.get("custom_project_engineer"),
			}
		)

	if doc.status == "Open" and doc.expected_start_date and getdate(doc.expected_start_date) <= today_date:
		last = getdate(reports[0].report_date) if reports else None
		gap = date_diff(today_date, last) if last else None
		if last is None or gap > 2:
			items.append(
				{
					"item": _("Daily report"),
					"tag": _("Missing"),
					"tag_color": "red",
					"reason": _("no report for {0} days").format(gap) if last else _("no report yet"),
					"since": last,
					"owner": doc.get("custom_site_supervisor"),
				}
			)

	week_start = getdate(frappe.utils.get_first_day_of_week(today_date))
	week_delay = sum(flt(r.total_delay_hours) for r in reports if getdate(r.report_date) >= week_start)
	if week_delay:
		items.append(
			{
				"item": _("Delays"),
				"tag": None,
				"reason": _("{0} h lost this week").format(flt(week_delay, 1)),
				"since": week_start,
				"owner": None,
			}
		)
	return items


def summarise_report(report):
	return {
		"name": report.name,
		"report_date": report.report_date,
		"state": report.workflow_state or ("Approved" if report.docstatus == 1 else "Draft"),
		"work_done": [
			{"item": row.item, "qty": flt(row.qty_today), "uom": row.uom, "status": row.item_status}
			for row in report.work_items
		],
		"weather": " / ".join(filter(None, [report.weather_am, report.weather_pm])),
		"manpower": report.total_manpower,
		"machinery": [frappe.get_cached_value("Item", row.item, "item_name") or row.item for row in report.machinery],
		"delay_hours": flt(report.total_delay_hours),
		"delay_causes": sorted({row.cause for row in report.delays if row.cause}),
		"toolbox": report.toolbox_attendees if report.toolbox_meeting else None,
		"incidents": report.incidents,
		"next_target": report.next_target,
		"photos": [{"url": row.image, "stage": row.stage, "caption": row.caption} for row in report.photos[:3]],
	}
