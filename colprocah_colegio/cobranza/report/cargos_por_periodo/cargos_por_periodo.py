# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import flt

from colprocah_colegio.cobranza.generador import ESTADOS_ABIERTOS, nombre_periodo, periodo_de

ORIGENES = ("Cuota", "Seguro", "Préstamo", "Mora")
ETIQUETAS = {"Cuota": "Cuotas", "Seguro": "Seguros", "Préstamo": "Préstamos", "Mora": "Mora"}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	filters.hasta = filters.hasta or periodo_de()
	filters.desde = filters.desde or filters.hasta
	if filters.desde > filters.hasta:
		frappe.throw(_("El período Desde es posterior a Hasta."))

	cargos = get_cargos(filters)
	if filters.vista == "Detalle":
		return columnas_detalle(), cargos, None, None, resumen(cargos, filters)
	columns, data = por_colegiado(cargos, filters)
	return columns, data, None, None, resumen(cargos, filters)


def valor(cargo, filters):
	return flt(cargo.saldo) if filters.mostrar != "Total Generado" else flt(cargo.monto)


def get_cargos(filters):
	c = frappe.qb.DocType("Cargo")
	query = (
		frappe.qb.from_(c)
		.select(
			c.name, c.colegiado, c.nombre_colegiado, c.numero_colegiacion, c.lugar_trabajo, c.periodo,
			c.origen, c.item, c.descripcion, c.prioridad, c.monto, c.monto_facturado, c.saldo, c.estado,
			c.fecha_vencimiento,
		)
		.where(c.periodo >= filters.desde)
		.where(c.periodo <= filters.hasta)
		.orderby(c.nombre_colegiado)
		.orderby(c.periodo)
		.orderby(c.prioridad)
	)
	if filters.mostrar == "Total Generado":
		query = query.where(c.estado != "Anulado")
	else:
		query = query.where(c.estado.isin(ESTADOS_ABIERTOS))
	for campo in ("colegiado", "lugar_trabajo", "origen", "item"):
		if filters.get(campo):
			query = query.where(c[campo] == filters.get(campo))
	cargos = query.run(as_dict=True)
	set_nombre_lugar_trabajo(cargos)
	return cargos


def set_nombre_lugar_trabajo(cargos):
	"""Employer's name: the linked Customer, or the colegiado's free-text workplace."""
	empresas = {c.lugar_trabajo for c in cargos if c.lugar_trabajo}
	nombres = dict(
		frappe.get_all("Customer", filters={"name": ["in", list(empresas)]}, fields=["name", "customer_name"],
			as_list=True)
	) if empresas else {}
	sin_empresa = {c.colegiado for c in cargos if not c.lugar_trabajo}
	texto = dict(
		frappe.get_all("Customer", filters={"name": ["in", list(sin_empresa)]},
			fields=["name", "custom_nombre_lugar_trabajo"], as_list=True)
	) if sin_empresa else {}
	for c in cargos:
		c.nombre_lugar_trabajo = nombres.get(c.lugar_trabajo) if c.lugar_trabajo else texto.get(c.colegiado)


def periodos(filters):
	anio, mes = (int(x) for x in filters.desde.split("-"))
	salida = []
	while f"{anio:04d}-{mes:02d}" <= filters.hasta:
		salida.append(f"{anio:04d}-{mes:02d}")
		anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
	return salida


def por_colegiado(cargos, filters):
	lista = periodos(filters)
	columns = [
		{"fieldname": "colegiado", "label": _("Colegiado"), "fieldtype": "Link", "options": "Customer", "width": 120},
		{"fieldname": "numero_colegiacion", "label": _("Código"), "fieldtype": "Data", "width": 90},
		{"fieldname": "nombre_colegiado", "label": _("Nombre"), "fieldtype": "Data", "width": 240},
		{"fieldname": "nombre_lugar_trabajo", "label": _("Lugar de Trabajo"), "fieldtype": "Data", "width": 220},
	]
	columns += [
		{"fieldname": f"p_{p.replace('-', '_')}", "label": nombre_periodo(p), "fieldtype": "Currency", "width": 120}
		for p in lista
	]
	columns.append({"fieldname": "total", "label": _("Total"), "fieldtype": "Currency", "width": 130})

	filas = OrderedDict()
	for c in cargos:
		fila = filas.setdefault(
			c.colegiado,
			{
				"colegiado": c.colegiado,
				"numero_colegiacion": c.numero_colegiacion,
				"nombre_colegiado": c.nombre_colegiado,
				"lugar_trabajo": c.lugar_trabajo,
				"nombre_lugar_trabajo": c.nombre_lugar_trabajo,
				"total": 0,
			},
		)
		campo = f"p_{c.periodo.replace('-', '_')}"
		fila[campo] = fila.get(campo, 0) + valor(c, filters)
		fila["total"] += valor(c, filters)
	return columns, list(filas.values())


def columnas_detalle():
	return [
		{"fieldname": "name", "label": _("Cargo"), "fieldtype": "Link", "options": "Cargo", "width": 150},
		{"fieldname": "periodo", "label": _("Período"), "fieldtype": "Data", "width": 80},
		{"fieldname": "numero_colegiacion", "label": _("Código"), "fieldtype": "Data", "width": 90},
		{"fieldname": "nombre_colegiado", "label": _("Nombre"), "fieldtype": "Data", "width": 220},
		{"fieldname": "nombre_lugar_trabajo", "label": _("Lugar de Trabajo"), "fieldtype": "Data", "width": 180},
		{"fieldname": "origen", "label": _("Origen"), "fieldtype": "Data", "width": 90},
		{"fieldname": "descripcion", "label": _("Descripción"), "fieldtype": "Data", "width": 280},
		{"fieldname": "prioridad", "label": _("Prioridad"), "fieldtype": "Int", "width": 70},
		{"fieldname": "fecha_vencimiento", "label": _("Vencimiento"), "fieldtype": "Date", "width": 100},
		{"fieldname": "monto", "label": _("Monto"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "saldo", "label": _("Saldo"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "estado", "label": _("Estado"), "fieldtype": "Data", "width": 90},
	]


def resumen(cargos, filters):
	if not cargos:
		return None
	totales = {o: 0 for o in ORIGENES}
	for c in cargos:
		totales[c.origen] += valor(c, filters)
	salida = [
		{"label": _("Colegiados"), "value": len({c.colegiado for c in cargos}), "datatype": "Int"},
	]
	salida += [
		{"label": _(ETIQUETAS[o]), "value": totales[o], "datatype": "Currency"}
		for o in ORIGENES
		if totales[o]
	]
	salida.append(
		{"label": _("Total"), "value": sum(totales.values()), "datatype": "Currency", "indicator": "Blue"}
	)
	return salida
