"""Seguros in Cobranza (cuatrocubos_colegio): the hooks that make the active Afiliaciones de Seguro
generate cargos, show them on the Cuenta del Colegiado and classify them at the cutover."""

import frappe
from frappe.utils import add_months, cint, flt

from colprocah_colegio.seguros.utils import ESTADOS_SUSCRIPCION_CERRADA


def generar_cargos(gen, colegiado=None):
	"""cobranza_generar_cargos: one cargo per active afiliación in the generator's period."""
	from cuatrocubos_colegio.cobranza.generador import nombre_periodo

	af = frappe.qb.DocType("Afiliacion de Seguro")
	query = (
		frappe.qb.from_(af)
		.select(af.name, af.colegiado, af.plan, af.unidades)
		.where(af.fecha_afiliacion <= gen.fin)
		.where((af.estado == "Activa") | (af.fecha_baja >= gen.inicio))
	)
	if colegiado:
		query = query.where(af.colegiado == colegiado)
	planes = {}
	for a in query.run(as_dict=True):
		if not gen.facturable(a.colegiado):
			continue
		cuenta = gen.cuenta(a.colegiado)
		if not cuenta:
			continue
		plan = planes.get(a.plan) or planes.setdefault(a.plan, frappe.get_doc("Plan de Seguro", a.plan))
		condicion = plan.condicion_en_fecha(gen.inicio) or plan.condiciones[0]
		gen.agregar(
			a.colegiado,
			"Seguro",
			f"{a.colegiado}|{gen.periodo}|SEG|{a.name}",
			plan.item,
			cint(a.unidades) or 1,
			condicion.cuota_mensual,
			f"{plan.nombre_plan} — {nombre_periodo(gen.periodo)}",
			cuenta=cuenta,
			referencia_doctype="Afiliacion de Seguro",
			referencia_name=a.name,
		)


def resumen_colegiado(colegiado, resumen):
	"""cobranza_resumen_colegiado: active afiliaciones on the Cuenta del Colegiado form."""
	resumen["seguros"] = frappe.get_all(
		"Afiliacion de Seguro",
		filters={"colegiado": colegiado, "estado": "Activa"},
		fields=["name", "plan", "poliza", "unidades", "cuota_mensual", "suma_asegurada", "fecha_afiliacion"],
		order_by="fecha_afiliacion",
	)


def items_propios():
	"""cobranza_items_propios: seguros come from the afiliaciones and legacy PREST-* loans are added
	by hand, so neither is copied from the subscriptions into the Cuentas."""
	return set(frappe.get_all("Plan de Seguro", pluck="item")) | set(
		frappe.get_all("Item", filters={"item_code": ["like", "PREST%"]}, pluck="name")
	) | set(frappe.get_all("Item", filters={"item_code": ["like", "SEG-%"]}, pluck="name"))


def clasificar_borrador(colegiado, item):
	"""cobranza_clasificar_borrador: SEG-* lines are seguros (with their afiliación), PREST-* loans."""
	if item.startswith("SEG-"):
		afiliacion = afiliaciones().get((colegiado, item))
		extra = {"referencia_doctype": "Afiliacion de Seguro", "referencia_name": afiliacion} if afiliacion else {}
		return {"origen": "Seguro", **extra}
	if item.startswith("PREST"):
		return {"origen": "Préstamo"}
	return None


def afiliaciones():
	if not hasattr(frappe.local, "colprocah_afiliaciones"):
		frappe.local.colprocah_afiliaciones = {
			(a.colegiado, a.item): a.name
			for a in frappe.db.sql(
				"""select a.name, a.colegiado, p.item from `tabAfiliacion de Seguro` a
				join `tabPlan de Seguro` p on p.name = a.plan order by a.estado = 'Activa', a.fecha_afiliacion""",
				as_dict=1,
			)
		}
	return frappe.local.colprocah_afiliaciones


def antes_del_corte():
	"""cobranza_antes_del_corte: seguros billed by subscriptions without an active afiliación."""
	filas = frappe.db.sql(
		"""select distinct s.party, sp.item from tabSubscription s
		join `tabSubscription Plan Detail` d on d.parent = s.name
		join `tabSubscription Plan` sp on sp.name = d.plan
		where s.status not in %s and sp.item like 'SEG-%%'
			and not exists (
				select 1 from `tabAfiliacion de Seguro` a join `tabPlan de Seguro` p on p.name = a.plan
				where a.colegiado = s.party and a.estado = 'Activa' and p.item = sp.item)""",
		(ESTADOS_SUSCRIPCION_CERRADA,),
	)
	sin_afiliacion = [f"{p} {i}" for p, i in filas]
	print(f"   Seguros cobrados en suscripciones sin afiliación activa: {len(sin_afiliacion)} "
		f"(dejarán de cobrarse): {sin_afiliacion[:10]}")


def prestamos_personales_manuales(meses=3):
	"""cobranza_despues_de_crear_cuentas: colegiados billed PREST-PER lately, candidates for a fixed
	monthly charge with an end date."""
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
