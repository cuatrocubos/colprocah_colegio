# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_months, flt, getdate, today

ORIGENES = (("Cuota", "cuotas", "Cuotas"), ("Seguro", "seguros", "Seguros"), ("Préstamo", "prestamos", "Préstamos"),
	("Mora", "mora", "Mora"))


def execute(filters=None):
	filters = frappe._dict(filters or {})
	filters.hasta = getdate(filters.hasta or today())
	filters.desde = getdate(filters.desde or add_months(filters.hasta, -1))
	data = get_data(filters)
	return get_columns(filters), data, None, None, resumen(data)


def get_columns(filters):
	columns = [
		{"fieldname": "pagador", "label": _("Pagador"), "fieldtype": "Link", "options": "Customer", "width": 130},
		{"fieldname": "nombre_pagador", "label": _("Nombre"), "fieldtype": "Data", "width": 260},
		{"fieldname": "tipo_pagador", "label": _("Tipo"), "fieldtype": "Data", "width": 90},
	]
	if filters.detalle:
		columns += [
			{"fieldname": "cobro", "label": _("Cobro"), "fieldtype": "Link", "options": "Cobro", "width": 140},
			{"fieldname": "fecha", "label": _("Fecha"), "fieldtype": "Date", "width": 100},
			{"fieldname": "referencia", "label": _("Referencia"), "fieldtype": "Data", "width": 120},
		]
	else:
		columns.append({"fieldname": "cobros", "label": _("Cobros"), "fieldtype": "Int", "width": 80})
	columns.append({"fieldname": "colegiados", "label": _("Colegiados"), "fieldtype": "Int", "width": 90})
	columns += [
		{"fieldname": campo, "label": _(etiqueta), "fieldtype": "Currency", "width": 120}
		for _origen, campo, etiqueta in ORIGENES
	]
	columns.append({"fieldname": "total", "label": _("Total Recibido"), "fieldtype": "Currency", "width": 140})
	return columns


def get_data(filters):
	condiciones = ["c.docstatus = 1", "c.fecha between %(desde)s and %(hasta)s"]
	for campo in ("pagador", "tipo_pagador", "mode_of_payment"):
		if filters.get(campo):
			condiciones.append(f"c.{campo} = %({campo})s")
	filas = frappe.db.sql(
		f"""select c.name cobro, c.pagador, c.nombre_pagador, c.tipo_pagador, c.fecha, c.referencia,
			a.origen, sum(a.monto) monto, count(distinct a.colegiado) colegiados
		from tabCobro c join `tabCobro Aplicacion` a on a.parent = c.name and a.parenttype = 'Cobro'
		where {" and ".join(condiciones)}
		group by c.name, a.origen order by c.nombre_pagador, c.fecha""",
		filters,
		as_dict=1,
	)
	colegiados = dict(
		frappe.db.sql(
			f"""select c.name, count(*) from tabCobro c
			join `tabCobro Colegiado` cc on cc.parent = c.name and cc.monto > 0
			where {" and ".join(condiciones)} group by c.name""",
			filters,
		)
	)
	campo_de = {o: campo for o, campo, _e in ORIGENES}
	clave = "cobro" if filters.detalle else "pagador"
	salida = {}
	for f in filas:
		fila = salida.setdefault(
			f[clave],
			{
				"pagador": f.pagador,
				"nombre_pagador": f.nombre_pagador,
				"tipo_pagador": _(f.tipo_pagador),
				"cobro": f.cobro,
				"fecha": f.fecha,
				"referencia": f.referencia,
				"cobros": set(),
				"colegiados": 0,
				"total": 0,
				**{campo: 0 for _o, campo, _e in ORIGENES},
			},
		)
		if f.cobro not in fila["cobros"]:
			fila["cobros"].add(f.cobro)
			fila["colegiados"] += colegiados.get(f.cobro, 0)
		fila[campo_de.get(f.origen, "cuotas")] += flt(f.monto)
		fila["total"] += flt(f.monto)
	for fila in salida.values():
		fila["cobros"] = len(fila["cobros"])
	return list(salida.values())


def resumen(data):
	if not data:
		return None
	return [
		{"label": _("Pagadores"), "value": len({d["pagador"] for d in data}), "datatype": "Int"},
		{"label": _("Colegiados"), "value": sum(d["colegiados"] for d in data), "datatype": "Int"},
		*[
			{"label": _(etiqueta), "value": sum(d[campo] for d in data), "datatype": "Currency"}
			for _o, campo, etiqueta in ORIGENES
			if sum(d[campo] for d in data)
		],
		{"label": _("Total Recibido"), "value": sum(d["total"] for d in data), "datatype": "Currency",
			"indicator": "Green"},
	]
