"""codigo_colegiado -> numero_colegiacion, the fieldname CINAH uses, so shared code (e.g.
cuatrocubos_lending) reads the colegiado number the same way on every site. Labels are unchanged.

Runs before the doctype sync: columns are renamed in place, so the data stays and the synced
doctypes / fixtures find the new column already there.
"""

import re

import frappe
from frappe.model.utils.rename_field import (
	update_property_setters,
	update_reports,
	update_user_settings,
	update_users_report_view_settings,
)

OLD, NEW = "codigo_colegiado", "numero_colegiacion"

APP_DOCTYPES = (
	"Cargo",
	"Cobro Colegiado",
	"Cuenta del Colegiado",
	"Afiliacion de Seguro",
	"Reclamo de Seguro",
)


def execute():
	doctypes = set()

	for dt in frappe.get_all("Custom Field", {"fieldname": OLD}, pluck="dt"):
		old_name, new_name = f"{dt}-{OLD}", f"{dt}-{NEW}"
		if frappe.db.exists("Custom Field", new_name):
			frappe.throw(f"Cannot rename {old_name}: {new_name} already exists")
		rename_column(dt)
		frappe.db.sql(
			"update `tabCustom Field` set name = %s, fieldname = %s where name = %s", (new_name, NEW, old_name)
		)
		doctypes.add(dt)

	for dt in APP_DOCTYPES:
		if frappe.db.table_exists(dt) and rename_column(dt):
			doctypes.add(dt)

	for dt in doctypes:
		update_property_setters(dt, OLD, NEW)
		frappe.db.sql(
			"update `tabProperty Setter` set name = replace(name, %s, %s) where doc_type = %s and field_name = %s",
			(f"-{OLD}-", f"-{NEW}-", dt, NEW),
		)
		update_reports(dt, OLD, NEW)
		update_users_report_view_settings(dt, OLD, NEW)
		update_user_settings(dt, OLD, NEW)
		frappe.clear_cache(doctype=dt)

	replace_in_customizations()


def rename_column(dt):
	if frappe.db.has_column(dt, OLD) and not frappe.db.has_column(dt, NEW):
		frappe.db.rename_column(dt, OLD, NEW)
		return True
	return False


def replace_in_customizations():
	"""codigo_colegiado only ever meant this field, so replace it wherever site customizations
	mention it: search fields, field orders, fetch_from, print formats, scripts, reports."""
	pattern = re.compile(rf"\b{OLD}\b")
	targets = [
		("Property Setter", ("value",)),
		("Custom Field", ("depends_on", "mandatory_depends_on", "read_only_depends_on", "fetch_from", "insert_after")),
		("Print Format", ("html", "format_data", "css")),
		("Client Script", ("script",)),
		("Server Script", ("script",)),
		("Report", ("json", "query", "report_script", "javascript")),
	]
	for doctype, fields in targets:
		for row in frappe.get_all(doctype, fields=["name", *fields]):
			changes = {f: pattern.sub(NEW, row[f]) for f in fields if row.get(f) and pattern.search(row[f])}
			if changes:
				frappe.db.set_value(doctype, row.name, changes, update_modified=False)
