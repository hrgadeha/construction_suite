app_name = "construction_suite"
app_title = "Construction Suite"
app_publisher = "Hardik Gadesha"
app_description = "App to manage Construction Project"
app_email = "hardikgadesha@gmail.com"
app_license = "mit"
app_logo_url = "/assets/construction_suite/images/logo.png"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# No explicit "route" here on purpose: construction_suite ships no Workspace of its own (yet),
# so the client falls through to the first visible rail entry in our Dock/Sidebar instead
# (see frappe/tests/test_dock_preferences.py::TestTheLandingFloor for this fallback ladder).
add_to_apps_screen = [
	{
		"name": app_name,
		"logo": app_logo_url,
		"title": app_title,
		"sequence_id": 3,
	}
]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = "/assets/construction_suite/css/construction_suite.css"
# app_include_js = "/assets/construction_suite/js/construction_suite.js"

# include js, css files in header of web template
# web_include_css = "/assets/construction_suite/css/construction_suite.css"
# web_include_js = "/assets/construction_suite/js/construction_suite.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "construction_suite/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	"Quotation": "public/js/quotation.js",
	"Opportunity": "public/js/opportunity.js",
	"Budget": "public/js/budget.js",
	"Project": ["public/js/project.js", "public/js/bulk_sub_tasks.js", "public/js/project_site_progress.js"],
	"Task": ["public/js/task.js", "public/js/bulk_sub_tasks.js"],
}
doctype_list_js = {"Project": "public/js/project_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "construction_suite/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "construction_suite.utils.jinja_methods",
# 	"filters": "construction_suite.utils.jinja_filters"
# }

fixtures = [
	{
		"dt": "Custom Field",
		"filters": [
			[
				"module",
				"in",
				[
					"Construction Suite",
				],
			]
		],
	},
	{
		"dt": "Property Setter",
		"filters": [
			[
				"module",
				"in",
				[
					"Construction Suite",
				],
			]
		],
	},
	{
		"dt": "Role",
		"filters": [
			[
				"name",
				"in",
				[
					"BOQ Creator",
					"BOQ Reviewer",
					"BOQ Approver",
					"Quotation Creator",
					"Quotation Reviewer",
					"Quotation Approver",
				],
			]
		],
	},
	{
		"dt": "Workflow State",
		"filters": [
			[
				"name",
				"in",
				[
					"Draft",
					"Pending Review",
					"Pending Approval",
					"Approved",
					"Rejected",
					"Returned",
					"Cancelled",
				],
			]
		],
	},
	{
		"dt": "Workflow",
		"filters": [
			[
				"name",
				"in",
				[
					"Bill of Quantities Approval",
					"Quotation Approval",
					"Daily Progress Report Approval",
				],
			]
		],
	},
]

# Installation
# ------------

# before_install = "construction_suite.install.before_install"
# after_install = "construction_suite.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "construction_suite.uninstall.before_uninstall"
# after_uninstall = "construction_suite.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "construction_suite.utils.before_app_install"
# after_app_install = "construction_suite.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "construction_suite.utils.before_app_uninstall"
# after_app_uninstall = "construction_suite.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "construction_suite.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "construction_suite.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Sales Order": {
		"on_submit": "construction_suite.construction_suite.api.sales_order.on_submit",
	},
	"Project": {
		"validate": "construction_suite.construction_suite.api.site_progress.validate_project",
		"on_update": "construction_suite.construction_suite.api.site_progress.on_update_project",
	},
	"Task": {
		"validate": "construction_suite.construction_suite.api.site_progress.validate_task",
		"on_update": "construction_suite.construction_suite.api.site_progress.on_update_task",
	},
}

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"construction_suite.tasks.all"
# 	],
# 	"daily": [
# 		"construction_suite.tasks.daily"
# 	],
# 	"hourly": [
# 		"construction_suite.tasks.hourly"
# 	],
# 	"weekly": [
# 		"construction_suite.tasks.weekly"
# 	],
# 	"monthly": [
# 		"construction_suite.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "construction_suite.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "construction_suite.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "construction_suite.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
override_doctype_dashboards = {
	"Opportunity": "construction_suite.construction_suite.dashboard_overrides.get_opportunity_dashboard_data",
	"Quotation": "construction_suite.construction_suite.dashboard_overrides.get_quotation_dashboard_data",
	"Sales Order": "construction_suite.construction_suite.dashboard_overrides.get_sales_order_dashboard_data",
	"Project": "construction_suite.construction_suite.dashboard_overrides.get_project_dashboard_data",
	"Purchase Order": "construction_suite.construction_suite.dashboard_overrides.get_po_dashboard_data",
	"Purchase Invoice": "construction_suite.construction_suite.dashboard_overrides.get_pi_dashboard_data",
	"Sales Invoice": "construction_suite.construction_suite.dashboard_overrides.get_si_dashboard_data",
}

# override_doctype_dashboards = {
# 	"Task": "construction_suite.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["construction_suite.utils.before_request"]
# after_request = ["construction_suite.utils.after_request"]

# Job Events
# ----------
# before_job = ["construction_suite.utils.before_job"]
# after_job = ["construction_suite.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"construction_suite.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

