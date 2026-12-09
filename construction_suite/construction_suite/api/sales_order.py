# Copyright (c) 2026, Hardik Gadesha and contributors
# For license information, please see license.txt

import json

import frappe
from frappe.utils import escape_html, flt, format_date

# How each BOQ work type becomes a site-progress project: category, progress unit and quantity source.
WORK_TYPE_SETUP = {
	"Coring": {
		"project_type": "Coring Project",
		"uom": "Hole",
		"qty_field": "no_of_holes",
		"sub_type": "Obstruction Removal by RT Method",
	},
	"Demolition": {
		"project_type": "Demolition Project",
		"uom": "Cubic Meter",
		"qty_field": "total_demolition_volume",
		"sub_type": None,
	},
	"King Post Removal": {
		"project_type": "King Post Removal Project",
		"uom": "Tonne",
		"qty_field": "total_kingpost_weight",
		"sub_type": "King Post Cutting",
	},
	"Pile Installation": {
		"project_type": "ERSS Project",
		"uom": "Meter",
		"qty_field": "total_piling_length",
		"sub_type": "H Pile Installation",
	},
}
LUMP_SUM_UOM = "LS"


def on_submit(doc, method=None):
	if doc.get("project"):
		return

	boq = None
	if doc.get("custom_bill_of_quantities"):
		boq = frappe.get_doc("Bill of Quantities", doc.custom_bill_of_quantities)

	project = create_project_from_sales_order(doc, boq)
	frappe.db.set_value("Sales Order", doc.name, "project", project.name)
	doc.project = project.name

	if boq:
		create_tasks_from_boq_milestones(doc, boq, project)


def create_project_from_sales_order(doc, boq):
	start_date, end_date = get_milestone_date_range(boq) if boq else (None, None)

	project = frappe.get_doc(
		{
			"doctype": "Project",
			"project_name": doc.get("custom_project_name") or doc.customer_name or doc.name,
			"company": doc.company,
			"customer": doc.customer,
			"sales_order": doc.name,
			"expected_start_date": start_date,
			"expected_end_date": end_date,
			"percent_complete_method": "Task Weight",
			"estimated_costing": flt(boq.grand_total) if boq else 0,
		}
	)
	if boq:
		setup = WORK_TYPE_SETUP.get(boq.work_type) or {}
		project.update(
			{
				"custom_bill_of_quantities": boq.name,
				"custom_progress_uom": setup.get("uom") if frappe.db.exists("UOM", setup.get("uom")) else None,
				"custom_contract_qty": flt(boq.get(setup["qty_field"])) if setup else 0,
				"custom_work_sub_type": setup.get("sub_type"),
				"project_type": setup.get("project_type")
				if frappe.db.exists("Project Type", setup.get("project_type"))
				else None,
			}
		)
	project.insert(ignore_permissions=True)
	return project


def get_milestone_date_range(boq):
	start_dates = [row.start_date for row in boq.get("milestones", []) if row.start_date]
	end_dates = [row.end_date for row in boq.get("milestones", []) if row.end_date]
	if not start_dates or not end_dates:
		return None, None
	return min(start_dates), max(end_dates)


def create_tasks_from_boq_milestones(doc, boq, project):
	item_names = get_boq_item_names(boq)
	milestones = [row for row in boq.get("milestones", []) if row.milestone]
	planned_qty = split_contract_qty(project, milestones)
	casing = boq.diameter if boq.work_type == "Coring" else None
	lump_sum_uom = LUMP_SUM_UOM if frappe.db.exists("UOM", LUMP_SUM_UOM) else None

	for milestone in milestones:
		qty = planned_qty.get(milestone.name, 0)
		task = frappe.get_doc(
			{
				"doctype": "Task",
				"subject": milestone.milestone,
				"project": project.name,
				"company": doc.company,
				"is_milestone": 1,
				"exp_start_date": milestone.start_date,
				"exp_end_date": milestone.end_date,
				"description": build_milestone_task_description(milestone, boq, item_names),
				"custom_progress_uom": project.custom_progress_uom if qty else lump_sum_uom,
				"custom_planned_qty": qty,
				"task_weight": qty,
				"custom_casing_diameter": casing if qty else None,
			}
		)
		task.insert(ignore_permissions=True)


def is_lump_sum_milestone(milestone):
	"""Mobilisation / demobilisation are lump sum: they carry no quantity and no weight."""
	return "mobil" in (milestone.milestone or "").lower()


def split_contract_qty(project, milestones):
	"""Share the contract quantity across the work milestones in proportion to their days."""
	contract_qty = flt(project.get("custom_contract_qty"))
	work = [row for row in milestones if not is_lump_sum_milestone(row)]
	if not contract_qty or not work:
		return {}

	total_days = sum(flt(row.total_days) for row in work) or len(work)
	whole = contract_qty == int(contract_qty)
	shares, allocated = {}, 0
	for index, row in enumerate(work):
		if index == len(work) - 1:
			share = contract_qty - allocated
		else:
			share = contract_qty * (flt(row.total_days) or 1) / total_days
			share = round(share) if whole else flt(share, 2)
		shares[row.name] = share
		allocated += share
	return shares


def get_boq_item_names(boq):
	item_codes = {row.item_code for row in boq.get("machinery_list", []) if row.item_code}
	item_codes |= {row.item_code for row in boq.get("manpower_list", []) if row.item_code}
	if not item_codes:
		return {}
	rows = frappe.get_all("Item", filters={"name": ["in", list(item_codes)]}, fields=["name", "item_name"])
	return {row.name: row.item_name for row in rows}


def build_milestone_task_description(milestone, boq, item_names):
	machinery_lines = describe_resources(milestone.machinery_json, boq.get("machinery_list", []), item_names)
	manpower_lines = describe_resources(milestone.manpower_json, boq.get("manpower_list", []), item_names)

	total_days = milestone.total_days or 0
	parts = [
		f"<p><strong>Milestone:</strong> {escape_html(milestone.milestone or '')}</p>",
		"<p><strong>Duration:</strong> {0} to {1} ({2} day{3})</p>".format(
			format_date(milestone.start_date) if milestone.start_date else "",
			format_date(milestone.end_date) if milestone.end_date else "",
			total_days,
			"" if total_days == 1 else "s",
		),
		build_resource_list_html("Machinery", machinery_lines),
		build_resource_list_html("Manpower", manpower_lines),
	]
	return "".join(parts)


def describe_resources(codes_json, source_rows, item_names):
	codes = parse_json_list(codes_json)
	rows_by_code = {row.item_code: row for row in source_rows if row.item_code}

	lines = []
	for code in codes:
		row = rows_by_code.get(code)
		name = item_names.get(code, code)
		if row and row.qty:
			lines.append(f"{name} (Qty: {flt(row.qty)})")
		else:
			lines.append(name)
	return lines


def build_resource_list_html(label, lines):
	if not lines:
		return f"<p><strong>{label}:</strong> None assigned</p>"
	items = "".join(f"<li>{escape_html(line)}</li>" for line in lines)
	return f"<p><strong>{label}:</strong></p><ul>{items}</ul>"


def parse_json_list(value):
	if not value:
		return []
	try:
		data = json.loads(value)
	except (TypeError, ValueError):
		return []
	return data if isinstance(data, list) else []