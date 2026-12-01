# Copyright (c) 2026, Hardik Gadesha and contributors
# For license information, please see license.txt

import json
import math
import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, flt, getdate

from construction_suite.construction_suite.doctype.project_planning.project_planning import count_working_days

DIAMETER_HOLES_PER_DAY_BREAKPOINTS = [
	(300, 6),
	(500, 3),
	(750, 2),
	(1000, 1),
	(1500, 0.5),
	(1800, 0.33),
]
DIAMETER_HOLES_PER_DAY_FALLBACK = 0.25

CONCRETE_HARDNESS_FACTORS = {
	"normal": 1.0,
	"reinforced": 1.2,
	"high_grade": 1.5,
	"pile_cap": 2.0,
}


def get_holes_per_day(diameter_mm):
	for max_mm, holes_per_day in DIAMETER_HOLES_PER_DAY_BREAKPOINTS:
		if diameter_mm <= max_mm:
			return holes_per_day
	return DIAMETER_HOLES_PER_DAY_FALLBACK


def parse_diameter_mm(diameter):
	digits = "".join(ch for ch in (diameter or "") if ch.isdigit())
	return int(digits) if digits else 600


def parse_json_list(value):
	if not value:
		return []
	try:
		data = json.loads(value)
	except (TypeError, ValueError):
		return []
	return data if isinstance(data, list) else []


def sum_resource_daily_cost(item_codes, source_rows):
	daily_cost_by_code = {row.item_code: flt(row.qty) * flt(row.rate) for row in source_rows if row.item_code}
	return sum(daily_cost_by_code.get(code, 0) for code in item_codes)


class BillofQuantities(Document):
	def validate(self):
		self.calculate_total_mob_days()
		self.calculate_estimated_coring_work_days()
		self.calculate_demolition_scope()
		self.calculate_kingpost_scope()
		self.calculate_piling_scope()
		self.calculate_total_days()
		self.sync_row_days_with_total_days()
		self.calculate_machinery_amounts()
		self.calculate_manpower_amounts()
		self.calculate_material_amounts()
		self.calculate_diamond_bit_consumable()
		self.calculate_total_machinery_cost()
		self.calculate_mobilisation_costs()
		self.calculate_total_management_and_compliance_cost()
		self.calculate_sub_total()
		self.calculate_grand_total()
		self.calculate_milestone_days()
		self.calculate_planned_total_days()
		self.planned_working_days = count_working_days(self.milestones)
		self.calculate_milestone_costs()
		self.calculate_planned_total_cost()

	def calculate_total_mob_days(self):
		self.total_mob_days = flt(self.mob_days) + flt(self.demob_days)

	def calculate_estimated_coring_work_days(self):
		holes = flt(self.no_of_holes)
		days_per_coring_point = flt(self.days_per_coring_point)
		holes_per_day = get_holes_per_day(parse_diameter_mm(self.diameter))
		if days_per_coring_point > 0:
			coring_work_days = math.ceil(holes * days_per_coring_point)
		else:
			coring_work_days = math.ceil(holes / holes_per_day) if holes_per_day else 0
		self.estimated_coring_work_days = coring_work_days

	def calculate_demolition_scope(self):
		self.slab_volume = flt(self.slab_length) * flt(self.slab_width) * flt(self.slab_thickness)
		self.wall_volume = flt(self.wall_length) * flt(self.wall_width) * flt(self.wall_thickness)
		self.beam_volume = flt(self.beam_length) * flt(self.beam_width) * flt(self.beam_thickness)
		self.total_demolition_volume = flt(self.slab_volume) + flt(self.wall_volume) + flt(self.beam_volume)

		rate = flt(self.demolition_productivity_rate)
		if not rate:
			self.estimated_demolition_days = 0
			return

		effective_volume = self.total_demolition_volume * self.get_hardness_factor()
		if self.demolition_productivity_basis == "Hour per m3":
			self.estimated_demolition_days = math.ceil((effective_volume * rate) / 8)
		else:
			self.estimated_demolition_days = math.ceil(effective_volume / rate)

	def calculate_kingpost_scope(self):
		rate = flt(self.kingpost_productivity_rate)
		self.estimated_kingpost_days = math.ceil(flt(self.total_kingpost_weight) / rate) if rate else 0

	def calculate_piling_scope(self):
		self.total_piling_length = flt(self.piling_perimeter) * flt(self.piling_depth)
		rate = flt(self.piling_productivity_rate)
		self.estimated_piling_days = math.ceil(self.total_piling_length / rate) if rate else 0

	def get_estimated_work_days(self):
		return {
			"Demolition": flt(self.estimated_demolition_days),
			"King Post Removal": flt(self.estimated_kingpost_days),
			"Pile Installation": flt(self.estimated_piling_days),
		}.get(self.work_type, flt(self.estimated_coring_work_days))

	def calculate_total_days(self):
		self.total_days = self.get_estimated_work_days() + flt(self.mob_days) + flt(self.demob_days)

	def sync_row_days_with_total_days(self):
		for row in self.machinery_list:
			row.no_of_days = flt(self.total_days)
		for row in self.manpower_list:
			row.no_of_days = flt(self.total_days)

	def calculate_machinery_amounts(self):
		for row in self.machinery_list:
			row.machine_amount = flt(row.qty) * flt(row.rate) * flt(row.no_of_days)
			row.mob_amount = flt(row.qty) * flt(row.mob_premium)
			row.amount = row.machine_amount + row.mob_amount

	def calculate_manpower_amounts(self):
		total_manpower = 0
		total_manpower_cost = 0
		for row in self.manpower_list:
			row.amount = flt(row.qty) * flt(row.rate) * flt(row.no_of_days)
			total_manpower += flt(row.qty)
			total_manpower_cost += flt(row.amount)
		self.total_manpower = total_manpower
		self.total_manpower_cost = total_manpower_cost

	def calculate_material_amounts(self):
		total_material_cost = 0
		for row in self.material_list:
			row.amount = flt(row.qty) * flt(row.rate)
			total_material_cost += flt(row.amount)
		self.total_material_cost = total_material_cost

	def get_hardness_factor(self):
		for fieldname, factor in CONCRETE_HARDNESS_FACTORS.items():
			if self.get(fieldname):
				return factor
		return 1

	def calculate_diamond_bit_consumable(self):
		total_linear_metres = flt(self.no_of_holes) * flt(self.depth)
		hardness_factor = self.get_hardness_factor()
		self.diamond_bit_consumable_amount = flt(self.diamond_bit_consumable) * hardness_factor * total_linear_metres

	def calculate_total_machinery_cost(self):
		machinery_rows_cost = sum(flt(row.machine_amount) for row in self.machinery_list)
		self.total_machinery_cost = machinery_rows_cost + flt(self.diamond_bit_consumable_amount)

	def calculate_mobilisation_costs(self):
		mob_total_days = flt(self.mob_days) + flt(self.demob_days)
		base_mob_and_demob = mob_total_days * flt(self.mobilisation_cost_rate)
		equipment_premiums = sum(flt(row.mob_amount) for row in self.machinery_list)
		self.base_mob_and_demob = base_mob_and_demob
		self.equipment_premiums = equipment_premiums
		self.total_mob_cost = base_mob_and_demob + equipment_premiums

	def calculate_total_management_and_compliance_cost(self):
		total_days = flt(self.total_days)
		lump_sum_costs = (
			flt(self.pe_lifting_plan)
			+ flt(self.nce)
			+ flt(self.pe_calculation)
			+ flt(self.impact_assessment)
		)
		per_day_costs = (
			flt(self.ptw_management) + flt(self.noise_vib_monitor) + flt(self.waste_management)
		) * total_days
		diesel_cost = flt(self.diesel_rate) * flt(self.diesel_consumption) * total_days
		overhead_base = flt(self.total_manpower_cost) + flt(self.total_machinery_cost)
		overhead_cost = overhead_base * (flt(self.overhead) / 100) + flt(self.overhead_lump_sum)
		additional_compliance_cost = sum(
			flt(row.amount) for row in self.additional_compliance_items_list
		)

		self.total_management_and_compliance_cost = (
			lump_sum_costs + per_day_costs + diesel_cost + overhead_cost + additional_compliance_cost
		)

	def calculate_sub_total(self):
		self.sub_total = (
			flt(self.total_mob_cost)
			+ flt(self.total_manpower_cost)
			+ flt(self.total_machinery_cost)
			+ flt(self.total_material_cost)
			+ flt(self.total_management_and_compliance_cost)
		)

	def calculate_grand_total(self):
		sub_total = flt(self.sub_total)
		contingency_amount = sub_total * (flt(self.contingency) / 100)
		profit_margin_amount = (sub_total + contingency_amount) * (flt(self.profit_margin) / 100)
		self.contingency_amount = contingency_amount
		self.profit_margin_amount = profit_margin_amount
		self.grand_total = sub_total + contingency_amount + profit_margin_amount

	def calculate_milestone_days(self):
		for row in self.milestones:
			if row.start_date and row.end_date:
				row.total_days = date_diff(row.end_date, row.start_date) + 1
			else:
				row.total_days = 0

	def calculate_planned_total_days(self):
		start_dates = [getdate(row.start_date) for row in self.milestones if row.start_date]
		end_dates = [getdate(row.end_date) for row in self.milestones if row.end_date]

		if not start_dates or not end_dates:
			self.planned_total_days = 0
			return

		total_days = date_diff(max(end_dates), min(start_dates)) + 1
		self.planned_total_days = total_days if total_days > 0 else 0

	def calculate_milestone_costs(self):
		for row in self.milestones:
			days = flt(row.total_days)
			row.manpower_cost = sum_resource_daily_cost(parse_json_list(row.manpower_json), self.manpower_list) * days
			row.machinery_cost = (
				sum_resource_daily_cost(parse_json_list(row.machinery_json), self.machinery_list) * days
			)
			row.total_cost = flt(row.manual_cost) + flt(row.manpower_cost) + flt(row.machinery_cost)

	def calculate_planned_total_cost(self):
		self.planned_total_cost = sum(flt(row.total_cost) for row in self.milestones)


@frappe.whitelist()
def create_new_boq_version(source_name):
	source = frappe.get_doc("Bill of Quantities", source_name)
	if source.workflow_state != "Rejected":
		frappe.throw(_("Only a Rejected BOQ can be used to create a new version."))

	new_doc = frappe.copy_doc(source)
	new_doc.workflow_state = "Draft"
	new_doc.previous_version = source.name
	new_doc.insert()

	target_name = get_next_boq_version_name(source.name)
	frappe.rename_doc("Bill of Quantities", new_doc.name, target_name, force=True)

	return target_name


def get_next_boq_version_name(name):
	match = re.match(r"^(.*)-(\d+)$", name)
	base, version = (match.group(1), int(match.group(2))) if match else (name, 0)

	while True:
		version += 1
		candidate = f"{base}-{version}"
		if not frappe.db.exists("Bill of Quantities", candidate):
			return candidate