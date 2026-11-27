from frappe import _


def get_data():
	return {
		"fieldname": "cobro",
		"transactions": [{"label": _("Facturación"), "items": ["Sales Invoice", "Payment Entry"]}],
	}
