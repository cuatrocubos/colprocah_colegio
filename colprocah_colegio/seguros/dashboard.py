from frappe import _


def customer(data):
	"""Show the colegiado's afiliaciones and reclamos on the Customer form."""
	data.setdefault("non_standard_fieldnames", {}).update(
		{"Afiliacion de Seguro": "colegiado", "Reclamo de Seguro": "colegiado"}
	)
	data.setdefault("transactions", []).append(
		{"label": _("Seguros"), "items": ["Afiliacion de Seguro", "Reclamo de Seguro"]}
	)
	return data
