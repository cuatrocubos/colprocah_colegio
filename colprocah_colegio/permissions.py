import frappe


def check_app_permission():
	"""Show the Colegio app on Desktop to desk users who can reach any of its modules."""
	if frappe.session.user == "Administrator":
		return True

	# Website users cannot open desk routes, so the icon would only lead to a 403
	if frappe.get_cached_value("User", frappe.session.user, "user_type") == "Website User":
		return False

	allowed = set(frappe.get_user().get_can_read() or [])
	modules = frappe.get_all(
		"DocType",
		filters={"module": ["in", ["Colprocah Colegio", "Seguros", "Cobranza"]], "istable": 0},
		pluck="name",
	)
	return bool(allowed.intersection(modules)) or frappe.has_permission("Sales Invoice", ptype="read")
