# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

"""Account statement of one colegiado.

Paid amounts come from submitted Sales Invoices, placed in the month of their original period
(`custom_original_posting_date`). What is still owed comes from Cobranza's open Cargos; before
the cutover (no `fecha_corte` in Configuracion de Cobranza) it comes from the draft invoices the
Subscriptions left behind.
"""

import frappe
from frappe import _
from frappe.utils import date_diff, flt, get_first_day, getdate, today

from colprocah_colegio.cobranza.generador import ESTADOS_ABIERTOS, MESES, nombre_periodo

CUOTA_ORDINARIA = ("CO-I", "CO-M")
VISTAS = ("Resumen Anual", "Cargos Pendientes", "Pagos")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.customer:
		return [], []
	filters.to_date = getdate(filters.to_date or today())
	filters.from_date = getdate(filters.from_date) if filters.from_date else None
	if filters.from_date and filters.from_date > filters.to_date:
		frappe.throw(_("La fecha Desde es posterior a Hasta."))
	filters.item_codes = items_del_filtro(filters)

	pagos = get_pagos(filters)
	pendientes = get_pendientes(filters)
	summary = resumen(filters, pagos, pendientes)

	vista = filters.vista if filters.vista in VISTAS else "Resumen Anual"
	if vista == "Pagos":
		return columnas_pagos(), pagos, None, None, summary
	if vista == "Cargos Pendientes":
		return columnas_pendientes(), pendientes, None, None, summary
	columns, data = resumen_anual(pagos, pendientes)
	# a total row would add up the Pagado and Pendiente rows
	return columns, data, None, None, summary, True


def items_del_filtro(filters):
	"""Item codes to include, or None for every concept."""
	if filters.conceptos == "Todos":
		return None
	if filters.conceptos == "Un Concepto":
		if not filters.item:
			frappe.throw(_("Seleccione el concepto."))
		return (filters.item,)
	return CUOTA_ORDINARIA


# ---------------------------------------------------------------- data


def get_pagos(filters):
	"""Submitted invoice lines (credit notes negative), by their original period."""
	conditions = [
		"si.docstatus = 1",
		"si.customer = %(customer)s",
		"coalesce(si.custom_original_posting_date, si.posting_date) <= %(to_date)s",
	]
	if filters.from_date:
		conditions.append("coalesce(si.custom_original_posting_date, si.posting_date) >= %(from_date)s")
	if filters.item_codes:
		conditions.append("sii.item_code in %(item_codes)s")
	cobro = "si.cobro" if frappe.db.has_column("Sales Invoice", "cobro") else "null"
	pagos = frappe.db.sql(
		f"""
		select
			si.name as factura, si.posting_date as fecha,
			coalesce(si.custom_original_posting_date, si.posting_date) as fecha_original,
			si.is_return, {cobro} as cobro,
			sii.item_code as item, sii.description as descripcion, sii.base_amount as monto
		from `tabSales Invoice` si
		inner join `tabSales Invoice Item` sii on sii.parent = si.name
		where {" and ".join(conditions)}
		order by fecha_original, si.posting_date, si.name, sii.idx
		""",
		filters,
		as_dict=True,
	)
	for p in pagos:
		p.periodo = p.fecha_original.strftime("%Y-%m")
		p.nombre_periodo = nombre_periodo(p.periodo)
	return pagos


def get_pendientes(filters):
	if frappe.db.get_single_value("Configuracion de Cobranza", "fecha_corte"):
		pendientes = cargos_abiertos(filters)
	else:
		pendientes = borradores(filters)
	hoy = getdate(today())
	for p in pendientes:
		p.nombre_periodo = nombre_periodo(p.periodo)
		p.dias_vencido = max(date_diff(hoy, p.fecha_vencimiento), 0) if p.fecha_vencimiento else 0
	return pendientes


def cargos_abiertos(filters):
	conditions = [
		"colegiado = %(customer)s",
		f"estado in ({', '.join(frappe.db.escape(e) for e in ESTADOS_ABIERTOS)})",
		"periodo <= %(hasta)s",
	]
	values = {"customer": filters.customer, "hasta": filters.to_date.strftime("%Y-%m"), "item_codes": filters.item_codes}
	if filters.from_date:
		conditions.append("periodo >= %(desde)s")
		values["desde"] = filters.from_date.strftime("%Y-%m")
	if filters.item_codes:
		conditions.append("item in %(item_codes)s")
	return frappe.db.sql(
		f"""
		select 'Cargo' as tipo_documento, name as documento, periodo, origen, item, descripcion,
			fecha_vencimiento, monto, saldo, estado
		from tabCargo
		where {" and ".join(conditions)}
		order by periodo, prioridad, name
		""",
		values,
		as_dict=True,
	)


def borradores(filters):
	"""Before the cutover, what is owed is the subscriptions' draft invoices."""
	conditions = [
		"si.docstatus = 0",
		"si.customer = %(customer)s",
		"si.custom_original_posting_date is not null",
		"si.custom_original_posting_date <= %(to_date)s",
	]
	if filters.from_date:
		conditions.append("si.custom_original_posting_date >= %(from_date)s")
	if filters.item_codes:
		conditions.append("sii.item_code in %(item_codes)s")
	filas = frappe.db.sql(
		f"""
		select 'Sales Invoice' as tipo_documento, si.name as documento,
			date_format(si.custom_original_posting_date, '%%Y-%%m') as periodo, 'Borrador' as origen,
			sii.item_code as item, sii.description as descripcion, si.due_date as fecha_vencimiento,
			sii.base_amount as monto, sii.base_amount as saldo, 'Borrador' as estado
		from `tabSales Invoice` si
		inner join `tabSales Invoice Item` sii on sii.parent = si.name
		where {" and ".join(conditions)}
		order by si.custom_original_posting_date, si.name, sii.idx
		""",
		filters,
		as_dict=True,
	)
	inicio_mes = get_first_day(today())
	for f in filas:
		# drafts of past periods are overdue whatever their due date says
		if getdate(f"{f.periodo}-01") < inicio_mes:
			f.fecha_vencimiento = min(getdate(f.fecha_vencimiento or inicio_mes), inicio_mes)
	return filas


# ---------------------------------------------------------------- views


def resumen_anual(pagos, pendientes):
	columns = [
		{"fieldname": "anio", "label": _("Año"), "fieldtype": "Data", "width": 70},
		{"fieldname": "tipo", "label": _("Tipo"), "fieldtype": "Data", "width": 95},
	]
	columns += [
		{"fieldname": f"month_{m:02d}", "label": _(nombre), "fieldtype": "Currency", "width": 105}
		for m, nombre in enumerate(MESES, start=1)
	]
	columns.append({"fieldname": "total", "label": _("Total"), "fieldtype": "Currency", "width": 120})

	pagado, pendiente = {}, {}
	for p in pagos:
		anio, mes = (int(x) for x in p.periodo.split("-"))
		pagado.setdefault(anio, {}).setdefault(mes, 0)
		pagado[anio][mes] += flt(p.monto)
	for p in pendientes:
		anio, mes = (int(x) for x in p.periodo.split("-"))
		pendiente.setdefault(anio, {}).setdefault(mes, 0)
		pendiente[anio][mes] += flt(p.saldo)

	data = []
	for anio in sorted(set(pagado) | set(pendiente)):
		data.append(fila_anual(anio, _("Pagado"), pagado.get(anio, {})))
		if pendiente.get(anio):
			data.append(fila_anual(anio, _("Pendiente"), pendiente[anio], es_pendiente=1))
	return columns, data


def fila_anual(anio, tipo, por_mes, es_pendiente=0):
	fila = {"anio": str(anio), "tipo": tipo, "es_pendiente": es_pendiente}
	for m in range(1, 13):
		fila[f"month_{m:02d}"] = por_mes.get(m, 0)
	fila["total"] = sum(por_mes.values())
	return fila


def columnas_pagos():
	return [
		{"fieldname": "fecha", "label": _("Fecha"), "fieldtype": "Date", "width": 100},
		{"fieldname": "factura", "label": _("Factura"), "fieldtype": "Link", "options": "Sales Invoice", "width": 140},
		{"fieldname": "nombre_periodo", "label": _("Período"), "fieldtype": "Data", "width": 130},
		{"fieldname": "item", "label": _("Concepto"), "fieldtype": "Link", "options": "Item", "width": 120},
		{"fieldname": "descripcion", "label": _("Descripción"), "fieldtype": "Data", "width": 280},
		{"fieldname": "monto", "label": _("Monto"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "cobro", "label": _("Cobro"), "fieldtype": "Link", "options": "Cobro", "width": 140},
	]


def columnas_pendientes():
	return [
		{"fieldname": "nombre_periodo", "label": _("Período"), "fieldtype": "Data", "width": 130},
		{"fieldname": "tipo_documento", "label": _("Tipo"), "fieldtype": "Data", "hidden": 1},
		{
			"fieldname": "documento",
			"label": _("Documento"),
			"fieldtype": "Dynamic Link",
			"options": "tipo_documento",
			"width": 150,
		},
		{"fieldname": "origen", "label": _("Origen"), "fieldtype": "Data", "width": 90},
		{"fieldname": "descripcion", "label": _("Descripción"), "fieldtype": "Data", "width": 280},
		{"fieldname": "fecha_vencimiento", "label": _("Vencimiento"), "fieldtype": "Date", "width": 100},
		{"fieldname": "dias_vencido", "label": _("Días Vencido"), "fieldtype": "Int", "width": 95, "disable_total": 1},
		{"fieldname": "monto", "label": _("Monto"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "saldo", "label": _("Saldo"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "estado", "label": _("Estado"), "fieldtype": "Data", "width": 90},
	]


def resumen(filters, pagos, pendientes):
	colegiado = frappe.db.get_value(
		"Customer",
		filters.customer,
		["customer_name", "numero_colegiacion", "condicion", "fecha_ingreso"],
		as_dict=True,
	) or frappe._dict()
	company = frappe.defaults.get_user_default("company") or frappe.defaults.get_global_default("company")
	currency = frappe.get_cached_value("Company", company, "default_currency") if company else None

	pagado = sum(flt(p.monto) for p in pagos)
	saldo = sum(flt(p.saldo) for p in pendientes)
	vencido = sum(flt(p.saldo) for p in pendientes if p.dias_vencido)
	ultimo_pago = max((p.fecha for p in pagos if not p.is_return), default=None)

	def moneda(label, value, indicator=None):
		return {"label": label, "value": value, "datatype": "Currency", "currency": currency, "indicator": indicator}

	return [
		{"label": _("Colegiado"), "value": colegiado.customer_name or filters.customer, "datatype": "Data"},
		{"label": _("Código"), "value": colegiado.numero_colegiacion or "—", "datatype": "Data"},
		{
			"label": _("Condición"),
			"value": colegiado.condicion or "—",
			"datatype": "Data",
			"indicator": "Green" if colegiado.condicion == "Activo" else "Orange",
		},
		{"label": _("Fecha de Ingreso"), "value": colegiado.fecha_ingreso, "datatype": "Date"},
		moneda(_("Total Pagado"), pagado, "Blue"),
		{"label": _("Último Pago"), "value": ultimo_pago, "datatype": "Date"},
		moneda(_("Saldo Pendiente"), saldo, "Red" if saldo else "Green"),
		moneda(_("Vencido"), vencido, "Red" if vencido else "Green"),
		{
			"label": _("Meses con Saldo"),
			"value": len({p.periodo for p in pendientes if flt(p.saldo)}),
			"datatype": "Int",
			"indicator": "Red" if saldo else "Green",
		},
	]
