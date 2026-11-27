from frappe import _


def get_data():
	return {
		"fieldname": "cuenta",
		"transactions": [{"label": _("Cargos"), "items": ["Cargo"]}],
	}
