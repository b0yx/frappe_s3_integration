app_name = "frappe_s3_integration"
app_title = "Frappe S3 Integration"
app_publisher = "Khalid"
app_description = "S3-compatible cloud storage integration for Frappe & ERPNext attachments (AWS S3, Cloudflare R2, MinIO)"
app_email = "Khaled.s.alabsi@gmail.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "frappe_s3_integration",
# 		"logo": "/assets/frappe_s3_integration/logo.png",
# 		"title": "Frappe S3 Integration",
# 		"route": "/frappe_s3_integration",
# 		"has_permission": "frappe_s3_integration.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `frappe_s3_integration/dock/frappe_s3_integration/frappe_s3_integration.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/frappe_s3_integration/css/frappe_s3_integration.css"
# app_include_js = "/assets/frappe_s3_integration/js/frappe_s3_integration.js"

# include js, css files in header of web template
# web_include_css = "/assets/frappe_s3_integration/css/frappe_s3_integration.css"
# web_include_js = "/assets/frappe_s3_integration/js/frappe_s3_integration.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "frappe_s3_integration/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "frappe_s3_integration/public/icons.svg"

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
# 	"methods": "frappe_s3_integration.utils.jinja_methods",
# 	"filters": "frappe_s3_integration.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "frappe_s3_integration.install.before_install"
# after_install = "frappe_s3_integration.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "frappe_s3_integration.uninstall.before_uninstall"
# after_uninstall = "frappe_s3_integration.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "frappe_s3_integration.utils.before_app_install"
# after_app_install = "frappe_s3_integration.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "frappe_s3_integration.utils.before_app_uninstall"
# after_app_uninstall = "frappe_s3_integration.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "frappe_s3_integration.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "frappe_s3_integration.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "frappe_s3_integration.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["frappe_s3_integration.search.awesomebar_results"]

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
# 		"frappe_s3_integration.tasks.all"
# 	],
# 	"daily": [
# 		"frappe_s3_integration.tasks.daily"
# 	],
# 	"hourly": [
# 		"frappe_s3_integration.tasks.hourly"
# 	],
# 	"weekly": [
# 		"frappe_s3_integration.tasks.weekly"
# 	],
# 	"monthly": [
# 		"frappe_s3_integration.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "frappe_s3_integration.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "frappe_s3_integration.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "frappe_s3_integration.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "frappe_s3_integration.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["frappe_s3_integration.utils.before_request"]
# after_request = ["frappe_s3_integration.utils.after_request"]

# Job Events
# ----------
# before_job = ["frappe_s3_integration.utils.before_job"]
# after_job = ["frappe_s3_integration.utils.after_job"]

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
# 	"frappe_s3_integration.auth.validate"
# ]

# on_social_login = "frappe_s3_integration.auth.on_social_login"

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

# File Storage Hooks
# ------------------
write_file = "frappe_s3_integration.s3_storage.file_hooks.upload_to_s3"
delete_file_data_content = "frappe_s3_integration.s3_storage.file_hooks.delete_from_s3"

scheduler_events = {
	"hourly": [
		"frappe_s3_integration.s3_storage.migration.scheduled_auto_migrate",
	],
}

