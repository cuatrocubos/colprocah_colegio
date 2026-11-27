from frappe import _


def get_data():
	return {
		"fieldname": "plan",
		"transactions": [
			{"label": _("Asegurados"), "items": ["Afiliacion de Seguro", "Reclamo de Seguro"]},
		],
	}
