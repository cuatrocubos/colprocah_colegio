"""Phase 1 migration and parallel-run checks for Cobranza.

	bench --site <site> execute colprocah_colegio.cobranza.migracion.crear_cuentas
	bench --site <site> execute colprocah_colegio.cobranza.generador.generar_cargos --kwargs "{'periodo': '2026-07'}"
	bench --site <site> execute colprocah_colegio.cobranza.migracion.comparar_con_suscripciones --kwargs "{'periodo': '2026-07'}"

crear_cuentas is a dry run (rolled back) unless called with commit=1. Seguros are not copied:
they come from the Afiliaciones. Loans come from Lending; legacy PREST-PER loans are listed so
they can be added by hand as fixed monthly charges with an end date.
"""

from collections import defaultdict

import frappe
from frappe.utils import add_months, cint, flt, get_first_day

from colprocah_colegio.cobranza.generador import get_config, precio, rango_periodo
from colprocah_colegio.seguros.utils import ESTADOS_SUSCRIPCION_CERRADA


def crear_cuentas(commit=0):
	_crear_cuentas()
	prestamos_personales_manuales()
	terminar(commit)


def _crear_cuentas():
	"""A Cuenta del Colegiado for each colegiado with an open Subscription (non-seguro items)."""
	cfg = get_config()
	filas = frappe.db.sql(
		"""select s.name sub, s.party, s.start_date, sp.item, sp.price_determination, sp.cost, d.qty
		from tabSubscription s
		join `tabSubscription Plan Detail` d on d.parent = s.name
		join `tabSubscription Plan` sp on sp.name = d.plan
		where s.party_type = 'Customer' and s.status not in %s
		order by s.party, s.creation, d.idx""",
		(ESTADOS_SUSCRIPCION_CERRADA,),
		as_dict=1,
	)

	por_colegiado = defaultdict(lambda: {"subs": set(), "items": {}})
	sin_precio, duplicados = defaultdict(int), []
	for f in filas:
		if f.item.startswith("SEG-") or f.item.startswith("PREST"):
			continue
		datos = por_colegiado[f.party]
		datos["subs"].add(f.sub)
		tarifa = flt(f.cost) if f.price_determination == "Fixed Rate" else 0
		if not tarifa and not precio(f.item, frappe.utils.today(), cfg.price_list):
			sin_precio[f.item] += 1
			continue
		actual = datos["items"].get(f.item)
		if actual and actual["sub"] != f.sub:
			duplicados.append(f"{f.party} {f.item} en {actual['sub']} y {f.sub}")
			continue
		if actual:
			actual["qty"] += flt(f.qty)
			continue
		datos["items"][f.item] = {"sub": f.sub, "qty": flt(f.qty), "tarifa": tarifa, "desde": f.start_date}

	creadas = existentes = 0
	for colegiado, datos in por_colegiado.items():
		if frappe.db.exists("Cuenta del Colegiado", colegiado):
			existentes += 1
			continue
		cuenta = frappe.get_doc(
			{
				"doctype": "Cuenta del Colegiado",
				"colegiado": colegiado,
				"observaciones": "Creada desde la suscripción " + ", ".join(sorted(datos["subs"])),
			}
		)
		for item, d in datos["items"].items():
			cuenta.append(
				"cargos_programados",
				{
					"item": item,
					"frecuencia": "Mensual",
					"cantidad": d["qty"] or 1,
					"tarifa": d["tarifa"],
					"desde": get_first_day(d["desde"]),
				},
			)
		cuenta.insert()
		creadas += 1

	print(f"Cuentas creadas: {creadas}; ya existían: {existentes}")
	print(f"Conceptos sin precio, omitidos (p. ej. CO-M usado como cuotas atrasadas): {dict(sin_precio)}")
	print(f"Conceptos repetidos en dos suscripciones del mismo colegiado ({len(duplicados)}):")
	for d in duplicados:
		print("  ", d)
	return creadas


def prestamos_personales_manuales(meses=3):
	"""Colegiados billed PREST-PER lately: candidates for a fixed monthly charge with an end date."""
	ultima = frappe.db.sql(
		"""select max(si.posting_date) from `tabSales Invoice Item` sii
		join `tabSales Invoice` si on si.name = sii.parent where sii.item_code = 'PREST-PER' and si.docstatus < 2"""
	)[0][0]
	if not ultima:
		return
	filas = frappe.db.sql(
		"""select si.customer, si.customer_name, count(*) n, max(si.posting_date) ultima,
			substring_index(group_concat(sii.amount order by si.posting_date desc), ',', 1) ultimo_monto
		from `tabSales Invoice Item` sii join `tabSales Invoice` si on si.name = sii.parent
		where sii.item_code = 'PREST-PER' and si.docstatus < 2 and si.posting_date > %s
		group by si.customer order by si.customer_name""",
		add_months(ultima, -meses),
		as_dict=1,
	)
	print(f"PREST-PER facturado en los últimos {meses} meses ({len(filas)} colegiados; agregar a mano):")
	for f in filas:
		print(f"   {f.customer} {f.customer_name[:40]:40} {f.n} líneas, último {flt(f.ultimo_monto):,.2f} ({f.ultima})")


def comparar_con_suscripciones(periodo):
	"""Cargos of the period vs. what the subscriptions invoiced for it, by concept and colegiado."""
	inicio, fin = rango_periodo(periodo)
	facturado = frappe.db.sql(
		"""select si.customer, sii.item_code item, sum(sii.amount) monto
		from `tabSales Invoice` si join `tabSales Invoice Item` sii on sii.parent = si.name
		where ifnull(si.subscription, '') != '' and si.docstatus < 2
			and ifnull(si.custom_original_posting_date, si.posting_date) between %s and %s
		group by si.customer, sii.item_code""",
		(inicio, fin),
		as_dict=1,
	)
	cargos = frappe.db.sql(
		"""select colegiado customer, item, sum(monto) monto from tabCargo
		where periodo = %s and estado != 'Anulado' group by colegiado, item""",
		periodo,
		as_dict=1,
	)
	sus = {(r.customer, r.item): flt(r.monto) for r in facturado}
	car = {(r.customer, r.item): flt(r.monto) for r in cargos}

	por_item = defaultdict(lambda: [0, 0])
	for (c, i), m in sus.items():
		por_item[i][0] += m
	for (c, i), m in car.items():
		por_item[i][1] += m
	print(f"{'Concepto':14} {'Suscripciones':>14} {'Cargos':>14} {'Diferencia':>12}")
	for item in sorted(por_item):
		s, c = por_item[item]
		print(f"{item:14} {s:>14,.2f} {c:>14,.2f} {c - s:>12,.2f}")
	tot_s, tot_c = sum(v[0] for v in por_item.values()), sum(v[1] for v in por_item.values())
	print(f"{'TOTAL':14} {tot_s:>14,.2f} {tot_c:>14,.2f} {tot_c - tot_s:>12,.2f}")

	solo_sus = {c for c, _i in sus} - {c for c, _i in car}
	solo_car = {c for c, _i in car} - {c for c, _i in sus}
	distintos = {c for k in set(sus) & set(car) if abs(sus[k] - car[k]) > 0.01 for c in [k[0]]}
	condicion = dict(frappe.get_all("Customer", fields=["name", "condicion"], as_list=True))
	print(f"Colegiados solo en suscripciones: {len(solo_sus)} por condición {contar(solo_sus, condicion)}")
	print(f"Colegiados solo en cargos: {len(solo_car)}")
	print(f"Colegiados con montos distintos en el mismo concepto: {len(distintos)}")
	return {"solo_suscripciones": sorted(solo_sus), "solo_cargos": sorted(solo_car), "distintos": sorted(distintos)}


def contar(colegiados, condicion):
	conteo = defaultdict(int)
	for c in colegiados:
		conteo[condicion.get(c)] += 1
	return dict(conteo)


def terminar(commit):
	if cint(commit):
		frappe.db.commit()
		print("GUARDADO")
	else:
		frappe.db.rollback()
		print("PRUEBA: no se guardó nada (use commit=1)")
