# Copyright (c) 2026, Hardik Gadesha and contributors
# For license information, please see license.txt

"""Projects grouped by Project / Contract Code: one group row per code, one row per package."""

from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import flt

NO_CODE = "__no_code__"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	projects = get_projects(filters)
	obstructions = get_obstructions([p.name for p in projects])

	groups = OrderedDict()
	for project in projects:
		groups.setdefault(project.custom_contract_code or NO_CODE, []).append(project)

	data = []
	for code, members in groups.items():
		title = next((p.custom_contract_title for p in members if p.custom_contract_title), None)
		label = (
			_("No contract code")
			if code == NO_CODE
			else " · ".join(filter(None, [code, title, _("{0} package(s)").format(len(members))]))
		)
		data.append(
			{
				"name": code,
				"parent": None,
				"indent": 0,
				"project_code": label,
				"is_group": 1,
				"percent_complete": flt(
					sum(flt(p.percent_complete) for p in members) / len(members), 1
				),
			}
		)
		for p in members:
			data.append(
				{
					"name": p.name,
					"parent": code,
					"indent": 1,
					"project_code": p.custom_project_code or p.name,
					"project": p.name,
					"package": p.custom_package,
					"project_name": p.project_name,
					"project_type": p.project_type,
					"scope": ", ".join(obstructions.get(p.name, [])) or p.custom_work_sub_type,
					"customer": p.customer,
					"site_team": p.custom_site_team,
					"uom": p.custom_progress_uom,
					"percent_complete": flt(p.percent_complete, 1),
					"status": p.status,
				}
			)
	return get_columns(), data


def get_projects(filters):
	conditions = {}
	if not filters.get("include_cancelled"):
		conditions["status"] = ("!=", "Cancelled")
	for key, field in (("project_type", "project_type"), ("status", "status"), ("company", "company")):
		if filters.get(key):
			conditions[field] = filters[key]
	if filters.get("site_team"):
		conditions["custom_site_team"] = ("like", f"%{filters.site_team}%")
	if filters.get("contract_code"):
		conditions["custom_contract_code"] = filters.contract_code.strip().upper()

	projects = frappe.get_list(
		"Project",
		filters=conditions,
		fields=[
			"name",
			"project_name",
			"project_type",
			"status",
			"customer",
			"percent_complete",
			"custom_contract_code",
			"custom_contract_title",
			"custom_package",
			"custom_project_code",
			"custom_work_sub_type",
			"custom_site_team",
			"custom_progress_uom",
		],
		order_by="custom_contract_code asc, custom_project_code asc, name asc",
	)
	# projects without a code go last
	return sorted(projects, key=lambda p: (p.custom_contract_code is None, p.custom_contract_code or "", p.custom_project_code or p.name))


def get_obstructions(projects):
	if not projects:
		return {}
	rows = frappe.get_all(
		"Project Obstruction Type",
		filters={"parenttype": "Project", "parent": ("in", projects)},
		fields=["parent", "task_type"],
		order_by="idx asc",
	)
	out = {}
	for row in rows:
		out.setdefault(row.parent, []).append(row.task_type)
	return out


def get_columns():
	return [
		{"fieldname": "project_code", "label": _("Project ID"), "fieldtype": "Data", "width": 330},
		{"fieldname": "project", "label": _("ERP Record"), "fieldtype": "Link", "options": "Project", "width": 100},
		{"fieldname": "package", "label": _("Package"), "fieldtype": "Data", "width": 110},
		{"fieldname": "project_name", "label": _("Project Name"), "fieldtype": "Data", "width": 260},
		{"fieldname": "project_type", "label": _("Work Category"), "fieldtype": "Link", "options": "Project Type", "width": 140},
		{"fieldname": "scope", "label": _("Obstruction / Scope"), "fieldtype": "Data", "width": 170},
		{"fieldname": "customer", "label": _("Customer"), "fieldtype": "Link", "options": "Customer", "width": 170},
		{"fieldname": "site_team", "label": _("Site Team"), "fieldtype": "Data", "width": 110},
		{"fieldname": "uom", "label": _("Unit"), "fieldtype": "Data", "width": 70},
		{"fieldname": "percent_complete", "label": _("% Complete"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 90},
	]
