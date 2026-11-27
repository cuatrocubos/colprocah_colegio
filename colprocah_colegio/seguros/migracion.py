"""One-off migration of the existing seguros into the Seguros module.

Today each SEG-* item is a plan and the colegiado's Subscription is the only record of who is
insured. Enter the Aseguradoras and Pólizas (with their current vigencia) first, then:

	bench --site <site> execute colprocah_colegio.seguros.migracion.crear_planes \
		--kwargs "{'poliza_vida': '<póliza>', 'poliza_medico': '<póliza>'}"
	bench --site <site> execute colprocah_colegio.seguros.migracion.migrar_afiliaciones

Both are dry runs (rolled back) unless called with commit=1.
"""

import re
from collections import Counter, defaultdict

import frappe
from frappe.utils import add_months, cint, flt, today

from colprocah_colegio.seguros.utils import ESTADOS_SUSCRIPCION_CERRADA


def nombre_plan(item_code):
	m = re.match(r"SEG-VIDA-(\d+)$", item_code)
	if m:
		return f"Seguro de Vida Opción {m.group(1)}"
	m = re.match(r"SEG-MH-(\d+)-(CD|SD)$", item_code)
	if m:
		dep = "con Dependientes" if m.group(2) == "CD" else "sin Dependientes"
		return f"Seguro Médico Hospitalario Opción {m.group(1)} {dep}"
	return None


def suma_de_descripcion(texto):
	"""'Cuota Seguro de Vida Opción 1 L 100,000.00' -> 100000.0"""
	m = re.search(r"L\.?\s*([\d,]+(?:\.\d+)?)", frappe.utils.strip_html(texto or ""))
	return flt(m.group(1).replace(",", "")) if m else 0


def cuota_facturada(item_code, meses=3):
	"""Most frequent rate in the item's last months of billing, and how often each rate appeared."""
	ultima = frappe.db.sql(
		"""select max(si.posting_date) from `tabSales Invoice Item` sii
		join `tabSales Invoice` si on si.name = sii.parent
		where sii.item_code = %s and si.docstatus < 2""",
		item_code,
	)[0][0]
	if not ultima:
		return None, Counter()
	rates = frappe.db.sql(
		"""select sii.rate from `tabSales Invoice Item` sii
		join `tabSales Invoice` si on si.name = sii.parent
		where sii.item_code = %s and si.docstatus < 2 and si.posting_date > %s""",
		(item_code, add_months(ultima, -meses)),
		pluck=True,
	)
	conteo = Counter(flt(r, 2) for r in rates)
	return (conteo.most_common(1)[0][0] if conteo else None), conteo


def ultimo_precio(item_code, price_list):
	precio = frappe.get_all(
		"Item Price",
		filters={"item_code": item_code, "price_list": price_list},
		fields=["price_list_rate"],
		order_by="valid_from desc, creation desc",
		limit=1,
	)
	return flt(precio[0].price_list_rate) if precio else 0


def crear_planes(poliza_vida, poliza_medico=None, commit=0):
	"""Create a Plan de Seguro for each SEG-* item, with the current vigencia of its policy."""
	price_list = frappe.db.get_single_value("Selling Settings", "selling_price_list")
	polizas = {"VIDA": poliza_vida, "MH": poliza_medico}
	creados = []
	for item in frappe.get_all(
		"Item",
		filters={"item_code": ["like", "SEG-%"], "disabled": 0},
		fields=["name", "description"],
		order_by="name",
	):
		nombre = nombre_plan(item.name)
		poliza = polizas["VIDA" if item.name.startswith("SEG-VIDA") else "MH"]
		if not nombre or not poliza:
			print(f"OMITIDO {item.name}: sin nombre estándar o sin póliza")
			continue
		if frappe.db.exists("Plan de Seguro", {"item": item.name}):
			print(f"YA EXISTE plan para {item.name}")
			continue

		vigencia = frappe.db.get_value("Poliza de Seguro", poliza, ["vigencia_desde", "vigencia_hasta"], as_dict=1)
		facturada, conteo = cuota_facturada(item.name)
		precio = ultimo_precio(item.name, price_list)
		# The newest list price is the declared cuota; subscriptions often billed an older
		# Item Price row, so a different billed rate is flagged for review.
		cuota = precio or facturada
		suma = suma_de_descripcion(item.description)

		plan = frappe.get_doc(
			{
				"doctype": "Plan de Seguro",
				"nombre_plan": nombre,
				"poliza": poliza,
				"item": item.name,
				"con_dependientes": 1 if item.name.endswith("-CD") else 0,
				"condiciones": [
					{
						"fecha_desde": vigencia.vigencia_desde,
						"fecha_hasta": vigencia.vigencia_hasta,
						"suma_asegurada": suma,
						"cuota_mensual": cuota,
					}
				],
			}
		)
		plan.insert()
		creados.append(plan.name)
		revisar = "REVISAR " if not suma or (facturada and facturada != cuota) else ""
		print(
			f"{revisar}{item.name:13} -> {nombre:52} suma {suma:>12,.2f}  cuota {cuota:>9,.2f}"
			f"  (facturado {dict(conteo.most_common(4))})"
		)

	terminar(commit)
	return creados


def migrar_afiliaciones(commit=0):
	"""Create an Afiliación per colegiado and SEG item found in an open Subscription."""
	plan_por_item = dict(
		frappe.get_all("Plan de Seguro", filters={"activo": 1}, fields=["item", "name"], as_list=True)
	)
	filas = frappe.db.sql(
		"""select s.name sub, s.party, s.status, s.start_date, sp.item, d.qty
		from tabSubscription s
		join `tabSubscription Plan Detail` d on d.parent = s.name
		join `tabSubscription Plan` sp on sp.name = d.plan
		where s.party_type = 'Customer' and sp.item like 'SEG-%%'
		order by s.name, d.idx""",
		as_dict=1,
	)

	grupos = defaultdict(lambda: {"qty": 0})
	cerradas, sin_plan = Counter(), Counter()
	for f in filas:
		if f.status in ESTADOS_SUSCRIPCION_CERRADA:
			cerradas[f.item] += 1
			continue
		if f.item not in plan_por_item:
			sin_plan[f.item] += 1
			continue
		g = grupos[(f.sub, f.item)]
		g.update(sub=f.sub, party=f.party, item=f.item, start_date=f.start_date)
		g["qty"] += flt(f.qty)

	frappe.flags.migracion_seguros = True
	creadas, existentes, revisar = 0, 0, []
	condicion = dict(frappe.get_all("Customer", fields=["name", "condicion"], as_list=True))
	try:
		for g in grupos.values():
			plan = plan_por_item[g["item"]]
			existente = frappe.db.get_value(
				"Afiliacion de Seguro",
				{"colegiado": g["party"], "plan": plan, "estado": "Activa"},
				["name", "suscripcion"],
				as_dict=1,
			)
			if existente:
				existentes += 1
				if existente.suscripcion != g["sub"]:
					revisar.append(
						f"{g['party']} {g['item']} se factura en dos suscripciones: "
						f"{existente.suscripcion} y {g['sub']}"
					)
				continue
			primera = frappe.db.sql(
				"""select min(si.posting_date) from `tabSales Invoice` si
				join `tabSales Invoice Item` sii on sii.parent = si.name
				where si.customer = %s and sii.item_code = %s and si.docstatus < 2""",
				(g["party"], g["item"]),
			)[0][0]
			frappe.get_doc(
				{
					"doctype": "Afiliacion de Seguro",
					"colegiado": g["party"],
					"plan": plan,
					"unidades": cint(g["qty"]) or 1,
					"fecha_afiliacion": primera or g["start_date"] or today(),
					"suscripcion": g["sub"],
					"observaciones": "Migrada desde la suscripción " + g["sub"],
				}
			).insert()
			creadas += 1
			if cint(g["qty"]) > 1 or condicion.get(g["party"]) not in ("Activo", None):
				revisar.append(f"{g['party']} {condicion.get(g['party'])} {g['item']} x{cint(g['qty'])} ({g['sub']})")
	finally:
		frappe.flags.migracion_seguros = False

	print(f"Afiliaciones creadas: {creadas}; ya existían: {existentes}")
	print(f"Filas en suscripciones cerradas (omitidas): {dict(cerradas)}")
	print(f"Artículos sin plan activo (omitidos): {dict(sin_plan)}")
	print(f"Para revisar ({len(revisar)}): varias unidades o colegiado no Activo")
	for r in revisar:
		print("  ", r)
	terminar(commit)
	return creadas


def terminar(commit):
	if cint(commit):
		frappe.db.commit()
		print("GUARDADO")
	else:
		frappe.db.rollback()
		print("PRUEBA: no se guardó nada (use commit=1)")
