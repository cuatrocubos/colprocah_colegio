from . import __version__ as app_version

app_name = "colprocah_colegio"
app_title = "Colprocah Colegio"
app_publisher = "Cuatrocubos Soluciones"
app_description = "Personalizacion Colprocah"
app_email = "jgiron@cuatrocubos.com"
app_license = "MIT"

required_apps = ["erpnext", "cuatrocubos_colegio"]

# Apps
# ------------------

app_home = "/desk/colegio"

# The app's icon on Desktop. Its rail (Colegio, Seguros; Cobranza is its own app) is the Dock record shipped at
# colprocah_colegio/dock/colprocah_colegio/colprocah_colegio.json, and each module ships its
# Sidebar under <module>/sidebar/.
add_to_apps_screen = [
	{
		"name": app_name,
		"logo": "/assets/colprocah_colegio/images/colegio-logo.svg",
		"title": "Colegio",
		"route": app_home,
		"has_permission": "colprocah_colegio.permissions.check_app_permission",
		"sequence_id": 3,
	}
]

# Dual-tone icons used by the dock and the sidebar headers
app_include_icons = ["/assets/colprocah_colegio/icons/module-icons.svg"]

# Includes in <head>
# ------------------

fixtures = [
  {
    "dt": "Custom Field", "filters": [["module","like","Colprocah Colegio"]]
  }
]

# include js, css files in header of desk.html
# app_include_css = "/assets/colprocah_colegio/css/colprocah_colegio.css"
# app_include_js = "/assets/colprocah_colegio/js/colprocah_colegio.js"

# include js, css files in header of web template
# web_include_css = "/assets/colprocah_colegio/css/colprocah_colegio.css"
# web_include_js = "/assets/colprocah_colegio/js/colprocah_colegio.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "colprocah_colegio/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
#	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
#	"methods": "colprocah_colegio.utils.jinja_methods",
#	"filters": "colprocah_colegio.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "colprocah_colegio.install.before_install"
# after_install = "colprocah_colegio.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "colprocah_colegio.uninstall.before_uninstall"
# after_uninstall = "colprocah_colegio.uninstall.after_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "colprocah_colegio.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
#	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
#	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
#	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
#	"*": {
#		"on_update": "method",
#		"on_cancel": "method",
#		"on_trash": "method"
#	}
# }

# Loan / Loan Application customizations live in cuatrocubos_lending; the colegiado fields,
# Cobranza (cargos, cobros, loan installments) in cuatrocubos_colegio, extended here with seguros.

after_migrate = ["colprocah_colegio.cobranza_fam.configurar"]

scheduler_events = {
    "daily": ["colprocah_colegio.seguros.tasks.daily"],
}

override_doctype_dashboards = {
    "Customer": ["colprocah_colegio.seguros.dashboard.customer"],
}

# Cobranza extension points (see cuatrocubos_colegio/hooks.py)
cobranza_generar_cargos = ["colprocah_colegio.seguros.cobranza.generar_cargos"]
cobranza_resumen_colegiado = ["colprocah_colegio.seguros.cobranza.resumen_colegiado"]
cobranza_items_propios = ["colprocah_colegio.seguros.cobranza.items_propios"]
cobranza_clasificar_borrador = ["colprocah_colegio.seguros.cobranza.clasificar_borrador"]
cobranza_antes_del_corte = ["colprocah_colegio.seguros.cobranza.antes_del_corte"]
cobranza_despues_de_crear_cuentas = ["colprocah_colegio.seguros.cobranza.prestamos_personales_manuales"]

# Scheduled Tasks
# ---------------

# scheduler_events = {
#	"all": [
#		"colprocah_colegio.tasks.all"
#	],
#	"daily": [
#		"colprocah_colegio.tasks.daily"
#	],
#	"hourly": [
#		"colprocah_colegio.tasks.hourly"
#	],
#	"weekly": [
#		"colprocah_colegio.tasks.weekly"
#	],
#	"monthly": [
#		"colprocah_colegio.tasks.monthly"
#	],
# }

# Testing
# -------

# before_tests = "colprocah_colegio.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
#	"frappe.desk.doctype.event.event.get_events": "colprocah_colegio.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
#	"Task": "colprocah_colegio.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["colprocah_colegio.utils.before_request"]
# after_request = ["colprocah_colegio.utils.after_request"]

# Job Events
# ----------
# before_job = ["colprocah_colegio.utils.before_job"]
# after_job = ["colprocah_colegio.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
#	{
#		"doctype": "{doctype_1}",
#		"filter_by": "{filter_by}",
#		"redact_fields": ["{field_1}", "{field_2}"],
#		"partial": 1,
#	},
#	{
#		"doctype": "{doctype_2}",
#		"filter_by": "{filter_by}",
#		"partial": 1,
#	},
#	{
#		"doctype": "{doctype_3}",
#		"strict": False,
#	},
#	{
#		"doctype": "{doctype_4}"
#	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
#	"colprocah_colegio.auth.validate"
# ]
