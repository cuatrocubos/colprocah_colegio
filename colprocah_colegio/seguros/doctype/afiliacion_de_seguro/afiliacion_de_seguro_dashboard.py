from frappe import _


def get_data():
	return {
		"fieldname": "afiliacion",
		"non_standard_fieldnames": {"Afiliacion de Seguro": "afiliacion_anterior"},
		"transactions": [
			{"label": _("Reclamos"), "items": ["Reclamo de Seguro"]},
			{"label": _("Cambio de Plan"), "items": ["Afiliacion de Seguro"]},
		],
	}
