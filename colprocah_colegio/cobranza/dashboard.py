from frappe import _


def customer(data):
	"""Show the colegiado's Cuenta and cargos on the Customer form."""
	data.setdefault("non_standard_fieldnames", {}).update(
		{"Cuenta del Colegiado": "colegiado", "Cargo": "colegiado"}
	)
	data.setdefault("transactions", []).append(
		{"label": _("Cobranza"), "items": ["Cuenta del Colegiado", "Cargo"]}
	)
	return data
