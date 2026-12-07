# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today

from colprocah_colegio.seguros.utils import edad_en_fecha


def execute(filters=None):
	filters = frappe._dict(filters or {})
	fecha = getdate(filters.fecha or today())
	data = get_data(filters, fecha)
	return get_columns(), data, None, None, get_summary(data)


def get_columns():
	return [
		{"fieldname": "afiliacion", "label": _("Afiliación"), "fieldtype": "Link", "options": "Afiliacion de Seguro", "width": 140},
		{"fieldname": "numero_colegiacion", "label": _("Código"), "fieldtype": "Data", "width": 90},
		{"fieldname": "colegiado", "label": _("Colegiado"), "fieldtype": "Link", "options": "Customer", "width": 120},
		{"fieldname": "nombre_colegiado", "label": _("Nombre"), "fieldtype": "Data", "width": 240},
		{"fieldname": "numero_identificacion", "label": _("Identificación"), "fieldtype": "Data", "width": 130},
		{"fieldname": "fecha_nacimiento", "label": _("Fecha de Nacimiento"), "fieldtype": "Date", "width": 110},
		{"fieldname": "edad", "label": _("Edad"), "fieldtype": "Int", "width": 60},
		{"fieldname": "plan", "label": _("Plan"), "fieldtype": "Link", "options": "Plan de Seguro", "width": 220},
		{"fieldname": "poliza", "label": _("Póliza"), "fieldtype": "Link", "options": "Poliza de Seguro", "width": 140},
		{"fieldname": "unidades", "label": _("Unidades"), "fieldtype": "Int", "width": 70},
		{"fieldname": "suma_asegurada", "label": _("Suma Asegurada"), "fieldtype": "Currency", "width": 130},
		{"fieldname": "cuota_mensual", "label": _("Cuota Mensual"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "fecha_afiliacion", "label": _("Fecha de Afiliación"), "fieldtype": "Date", "width": 110},
		{"fieldname": "dependientes", "label": _("Dependientes"), "fieldtype": "Int", "width": 90},
		{"fieldname": "beneficiarios", "label": _("Beneficiarios"), "fieldtype": "Int", "width": 90},
	]


def get_data(filters, fecha):
	"""Afiliaciones in force on `fecha`: joined by then and not yet dado de baja."""
	af = frappe.qb.DocType("Afiliacion de Seguro")
	query = (
		frappe.qb.from_(af)
		.select(
			af.name.as_("afiliacion"),
			af.numero_colegiacion,
			af.colegiado,
			af.nombre_colegiado,
			af.numero_identificacion,
			af.fecha_nacimiento,
			af.plan,
			af.poliza,
			af.unidades,
			af.fecha_afiliacion,
		)
		.where(af.fecha_afiliacion <= fecha)
		.where((af.estado == "Activa") | (af.fecha_baja >= fecha))
		.orderby(af.poliza)
		.orderby(af.plan)
		.orderby(af.nombre_colegiado)
	)
	for campo in ("aseguradora", "poliza", "plan", "tipo_seguro", "colegiado"):
		if filters.get(campo):
			query = query.where(af[campo] == filters.get(campo))
	rows = query.run(as_dict=True)
	if not rows:
		return []

	nombres = [r.afiliacion for r in rows]
	dependientes = conteo_hijos("Dependiente Seguro", nombres)
	beneficiarios = conteo_hijos("Beneficiario Seguro", nombres)
	planes = {p: frappe.get_doc("Plan de Seguro", p) for p in {r.plan for r in rows}}

	for r in rows:
		condicion = planes[r.plan].condicion_en_fecha(fecha) or planes[r.plan].condiciones[0]
		r.suma_asegurada = flt(condicion.suma_asegurada) * cint(r.unidades)
		r.cuota_mensual = flt(condicion.cuota_mensual) * cint(r.unidades)
		r.edad = edad_en_fecha(r.fecha_nacimiento, fecha)
		r.dependientes = dependientes.get(r.afiliacion, 0)
		r.beneficiarios = beneficiarios.get(r.afiliacion, 0)
	return rows


def conteo_hijos(doctype, padres):
	return dict(
		frappe.db.sql(
			f"""select parent, count(*) from `tab{doctype}`
			where parenttype='Afiliacion de Seguro' and parent in %s group by parent""",
			(tuple(padres),),
		)
	)


def get_summary(data):
	if not data:
		return None
	return [
		{"label": _("Asegurados"), "value": len({r.colegiado for r in data}), "datatype": "Int"},
		{"label": _("Afiliaciones"), "value": len(data), "datatype": "Int"},
		{
			"label": _("Suma Asegurada Total"),
			"value": sum(flt(r.suma_asegurada) for r in data),
			"datatype": "Currency",
		},
		{
			"label": _("Cuotas Mensuales"),
			"value": sum(flt(r.cuota_mensual) for r in data),
			"datatype": "Currency",
			"indicator": "Green",
		},
	]
