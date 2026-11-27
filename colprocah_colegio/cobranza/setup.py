import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from colprocah_colegio.cobranza.doctype.configuracion_de_cobranza.configuracion_de_cobranza import setup_defaults


def get_custom_fields():
	return {
		"Sales Invoice": [
			{
				"fieldname": "cobro",
				"label": "Cobro",
				"fieldtype": "Link",
				"options": "Cobro",
				"insert_after": "customer_name",
				"read_only": 1,
				"no_copy": 1,
				"search_index": 1,
			},
		],
		"Sales Invoice Item": [
			{
				"fieldname": "cargo",
				"label": "Cargo",
				"fieldtype": "Link",
				"options": "Cargo",
				"insert_after": "item_name",
				"read_only": 1,
				"no_copy": 1,
				"search_index": 1,
			},
		],
		"Payment Entry": [
			{
				"fieldname": "cobro",
				"label": "Cobro",
				"fieldtype": "Link",
				"options": "Cobro",
				"insert_after": "party_name",
				"read_only": 1,
				"no_copy": 1,
				"search_index": 1,
			},
		],
	}


def after_migrate():
	# A module new to modules.txt is only synced once the cached module map is cleared
	# (bench clear-cache), so its doctypes may not exist yet on the first migrate.
	if not frappe.db.exists("DocType", "Cobro"):
		return
	create_custom_fields(get_custom_fields(), update=True)
	setup_defaults()
