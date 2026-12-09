# Copyright (c) 2026, Hardik Gadesha and contributors
# For license information, please see license.txt

import frappe

PROGRESS_UOMS = {"Hole": 1, "LS": 1}
PROJECT_TYPES = ["Coring Project", "Demolition Project", "ERSS Project", "King Post Removal Project"]
OBSTRUCTION_TYPES = [
	"RC Pile",
	"Bored Pile",
	"H-Pile",
	"Sheet Pile",
	"Sewer Pipe & Manhole",
	"Water Pipe & Drainage",
	"Bridge / Underpass",
]


def execute():
	for uom, whole_number in PROGRESS_UOMS.items():
		if not frappe.db.exists("UOM", uom):
			frappe.get_doc({"doctype": "UOM", "uom_name": uom, "must_be_whole_number": whole_number}).insert(
				ignore_permissions=True
			)

	for project_type in PROJECT_TYPES:
		if not frappe.db.exists("Project Type", project_type):
			frappe.get_doc({"doctype": "Project Type", "project_type": project_type}).insert(ignore_permissions=True)

	for task_type in OBSTRUCTION_TYPES:
		if not frappe.db.exists("Task Type", task_type):
			frappe.get_doc(
				{
					"doctype": "Task Type",
					"name": task_type,
					"description": "Obstruction type for coring / removal work",
				}
			).insert(ignore_permissions=True)
