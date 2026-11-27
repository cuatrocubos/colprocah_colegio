from frappe import _


def get_data():
	return {
		"fieldname": "aseguradora",
		"transactions": [
			{"label": _("Pólizas"), "items": ["Poliza de Seguro", "Plan de Seguro"]},
			{"label": _("Asegurados"), "items": ["Afiliacion de Seguro", "Reclamo de Seguro"]},
		],
	}
