# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from colprocah_colegio.cobranza.generador import CONDICIONES_NO_FACTURABLES


class ConfiguraciondeCobranza(Document):
	def validate(self):
		if not self.condiciones_facturables:
			frappe.throw(_("Indique al menos una condición que genere cargos."))
		if self.mora_activa:
			if not self.conceptos_mora:
				frappe.throw(_("Indique los conceptos que generan mora."))
			if self.item_mora in {c.item for c in self.conceptos_mora}:
				frappe.throw(_("El concepto de mora no puede generar mora."))
		if not 0 <= cint(self.dia_vencimiento) <= 31 or not 0 <= cint(self.dia_generacion) <= 31:
			frappe.throw(_("Los días de generación y vencimiento deben estar entre 0 y 31."))


def setup_defaults():
	"""after_migrate: give a fresh site the default billable condiciones.

	A module new to modules.txt is only synced once the cached module map is cleared
	(bench clear-cache), so the doctype may not exist yet on the first migrate."""
	if not frappe.db.exists("DocType", "Condicion Facturable"):
		return
	cfg = frappe.get_single("Configuracion de Cobranza")
	antes = cfg.as_dict()
	# fields added after the settings were first saved do not get their default
	guardados = set(
		frappe.db.sql_list("select field from tabSingles where doctype = 'Configuracion de Cobranza'")
	)
	for df in cfg.meta.fields:
		if df.default and df.fieldtype not in ("Table", "Check") and df.fieldname not in guardados:
			if df.fieldtype != "Link" or frappe.db.exists(df.options, df.default):
				cfg.set(df.fieldname, frappe.utils.cast(df.fieldtype, df.default))
	if not cfg.company:
		cfg.company = frappe.defaults.get_global_default("company")
	if not cfg.condiciones_facturables:
		opciones = frappe.get_meta("Customer").get_field("condicion").options.split("\n")
		for condicion in opciones:
			if condicion and condicion not in CONDICIONES_NO_FACTURABLES:
				cfg.append("condiciones_facturables", {"condicion": condicion})
	elif cfg.as_dict() == antes:
		return
	if not cfg.price_list:
		cfg.price_list = frappe.db.get_single_value("Selling Settings", "selling_price_list")
	if not frappe.db.exists("Item", cfg.item_prestamo or ""):
		cfg.item_prestamo = None
	if not frappe.db.exists("Item", cfg.item_mora or ""):
		cfg.item_mora = None
	cfg.flags.ignore_permissions = True
	cfg.save()
