from frappe import _


def get_data():
	return {
		"fieldname": "poliza",
		"transactions": [
			{"label": _("Planes"), "items": ["Plan de Seguro"]},
			{"label": _("Asegurados"), "items": ["Afiliacion de Seguro", "Reclamo de Seguro"]},
		],
	}
