"""Cutover from Subscriptions to Cobranza.

	bench --site <site> execute colprocah_colegio.cobranza.corte.ejecutar               # dry run
	bench --site <site> execute colprocah_colegio.cobranza.corte.ejecutar --kwargs "{'commit': 1}"

Run after the seguros migration (afiliaciones are read from the subscriptions) and with a fresh
database backup. In one transaction it:

1. creates the missing Cuentas del Colegiado from the open subscriptions;
2. turns every line of the open subscription draft invoices into a pending Cargo of the
   invoice's original month (lines already charged by an existing cargo of the same colegiado,
   month and concept are skipped), and deletes those drafts (kept in Deleted Documents, and
   listed in a CSV in the site's private files);
3. cancels the open subscriptions (status only: no closing invoice is generated);
4. generates the current month's cargos and records the cutover date.
"""

import csv
import io
from collections import Counter, OrderedDict, defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now_datetime, today

from colprocah_colegio.cobranza.generador import Generador, generar_cargos, get_config, nombre_periodo, periodo_de
from colprocah_colegio.cobranza.migracion import _crear_cuentas, terminar
from colprocah_colegio.seguros.utils import ESTADOS_SUSCRIPCION_CERRADA


def ejecutar(commit=0, incluir_no_facturables=1, forzar=0):
	cfg = get_config()
	if cfg.fecha_corte and not cint(forzar):
		frappe.throw(_("Las suscripciones ya se retiraron el {0}.").format(cfg.fecha_corte))

	print("1. Seguros cobrados en suscripciones sin afiliación activa")
	sin_afiliacion = seguros_sin_afiliacion()
	print(f"   {len(sin_afiliacion)} (dejarán de cobrarse): {sin_afiliacion[:10]}")

	print("2. Cuentas del Colegiado")
	_crear_cuentas()

	print("3. Borradores de suscripción → cargos")
	auditoria, borradores = migrar_borradores(cfg, cint(incluir_no_facturables))

	print("4. Eliminar borradores migrados")
	print(f"   {eliminar_borradores(borradores)} eliminados")

	print("5. Cancelar suscripciones")
	print(f"   {cancelar_suscripciones()} canceladas")

	print("6. Cargos del período actual")
	r = generar_cargos(periodo_de())
	print(f"   {r['periodo']}: {r['creados']} creados; {len(r['omitidos'])} omitidos")

	frappe.db.set_single_value("Configuracion de Cobranza", "fecha_corte", today())
	if cint(commit):
		guardar_auditoria(auditoria)
	terminar(commit)


def seguros_sin_afiliacion():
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
	return [f"{p} {i}" for p, i in filas]


def migrar_borradores(cfg, incluir_no_facturables):
	actual = periodo_de()
	lineas = frappe.db.sql(
		"""select si.name factura, si.customer colegiado,
			coalesce(si.custom_original_posting_date, si.from_date, si.posting_date) fecha,
			ifnull(si.total_advance, 0) anticipo, sii.name linea, sii.item_code item, sii.item_name,
			sii.amount, sii.prestamo_fam prestamo
		from `tabSales Invoice` si join `tabSales Invoice Item` sii on sii.parent = si.name
		where si.docstatus = 0 and ifnull(si.subscription, '') != '' and si.is_return = 0
			and si.company = %s
		order by si.customer, fecha, si.name, sii.idx""",
		cfg.company,
		as_dict=1,
	)
	con_anticipo = {l.factura for l in lineas if flt(l.anticipo)} | set(
		frappe.db.sql_list(
			"""select distinct a.parent from `tabSales Invoice Advance` a
			join `tabSales Invoice` si on si.name = a.parent
			where si.docstatus = 0 and a.allocated_amount > 0"""
		)
	)

	existentes = {
		(c.colegiado, c.periodo, c.item)
		for c in frappe.get_all("Cargo", fields=["colegiado", "periodo", "item"])
	}
	afiliacion = {
		(a.colegiado, a.item): a.name
		for a in frappe.db.sql(
			"""select a.name, a.colegiado, p.item from `tabAfiliacion de Seguro` a
			join `tabPlan de Seguro` p on p.name = a.plan order by a.estado = 'Activa', a.fecha_afiliacion""",
			as_dict=1,
		)
	}

	grupos = OrderedDict()
	auditoria = []
	omitidos = Counter()
	for l in lineas:
		periodo = min(periodo_de(l.fecha), actual)
		fila = [l.factura, l.colegiado, periodo, l.item, flt(l.amount)]
		if l.factura in con_anticipo:
			omitidos["factura con anticipo (se deja como borrador)"] += 1
			auditoria.append(fila + ["omitido: anticipo"])
			continue
		if flt(l.amount) <= 0:
			omitidos["monto cero"] += 1
			auditoria.append(fila + ["omitido: monto cero"])
			continue
		if (l.colegiado, periodo, l.item) in existentes:
			omitidos["ya existe un cargo del mes"] += 1
			auditoria.append(fila + ["omitido: cargo existente"])
			continue
		g = grupos.setdefault(
			(l.colegiado, periodo, l.item),
			{"monto": 0, "facturas": [], "item_name": l.item_name, "prestamo": l.prestamo},
		)
		g["monto"] = flt(g["monto"] + flt(l.amount), 2)
		if l.factura not in g["facturas"]:
			g["facturas"].append(l.factura)
		auditoria.append(fila + ["migrado"])

	generadores = {}
	condicion = dict(frappe.get_all("Customer", fields=["name", "condicion"], as_list=True))
	no_facturables = Counter()
	montos = defaultdict(float)
	creados = 0
	for (colegiado, periodo, item), g in grupos.items():
		gen = generadores.get(periodo) or generadores.setdefault(periodo, Generador(periodo, cfg))
		if not gen.facturable(colegiado):
			no_facturables[condicion.get(colegiado)] += 1
			if not incluir_no_facturables:
				continue
		origen = "Seguro" if item.startswith("SEG-") else "Préstamo" if item.startswith("PREST") else "Cuota"
		extra = {}
		if origen == "Seguro" and (colegiado, item) in afiliacion:
			extra = {"referencia_doctype": "Afiliacion de Seguro", "referencia_name": afiliacion[(colegiado, item)]}
		if g["prestamo"]:
			extra = {"referencia_doctype": "Loan", "referencia_name": g["prestamo"], "prestamo": g["prestamo"]}
		borrador = g["facturas"][0] + (f" (+{len(g['facturas']) - 1})" if len(g["facturas"]) > 1 else "")
		antes = gen.creados
		gen.agregar(
			colegiado,
			origen,
			f"BORRADOR|{colegiado}|{periodo}|{item}",
			item,
			1,
			g["monto"],
			f"{g['item_name']} — {nombre_periodo(periodo)}",
			cuenta=gen.cuenta(colegiado) or colegiado,
			borrador_migrado=borrador,
			**extra,
		)
		if gen.creados > antes:
			creados += 1
			montos[origen] += g["monto"]

	borradores = sorted({l.factura for l in lineas} - con_anticipo)
	print(f"   líneas: {len(lineas)} en {len(borradores) + len(con_anticipo)} borradores")
	print(f"   cargos creados: {creados} por {dict((k, round(v, 2)) for k, v in montos.items())}")
	print(f"   líneas omitidas: {dict(omitidos)}")
	print(f"   cargos de colegiados que ya no generan cargos (por condición): {dict(no_facturables)}"
		+ ("" if incluir_no_facturables else " — NO migrados"))
	if con_anticipo:
		print(f"   borradores con anticipo, revisar a mano: {sorted(con_anticipo)}")
	return auditoria, borradores


def eliminar_borradores(nombres):
	"""Delete the migrated drafts, keeping each one in Deleted Documents.

	A plain delete_doc queues one background job per document to clean its dynamic links;
	thousands of them overload the queue (QueueOverloaded) and block every other job until
	they drain. So that cleanup runs inline here. The drafts' only dynamic link is the
	subscription's own invoice history, so static links are still checked but that one is not."""
	from frappe.model.delete_doc import add_to_deleted_document, check_if_doc_is_linked, delete_dynamic_links

	for nombre in nombres:
		doc = frappe.get_doc("Sales Invoice", nombre)
		check_if_doc_is_linked(doc)
		doc.run_method("on_trash")
		frappe.delete_doc("Sales Invoice", nombre, ignore_permissions=True, for_reload=True)
		add_to_deleted_document(doc)
		delete_dynamic_links("Sales Invoice", nombre)
	return len(nombres)


def cancelar_suscripciones():
	nombres = frappe.get_all(
		"Subscription", filters={"status": ["not in", ESTADOS_SUSCRIPCION_CERRADA]}, pluck="name"
	)
	for nombre in nombres:
		frappe.db.set_value(
			"Subscription", nombre, {"status": "Cancelled", "cancelation_date": today()}, update_modified=True
		)
		frappe.get_doc("Subscription", nombre).add_comment(
			"Info", _("Cancelada al pasar las cuotas al módulo de Cobranza.")
		)
	return len(nombres)


def guardar_auditoria(filas):
	salida = io.StringIO()
	writer = csv.writer(salida)
	writer.writerow(["factura_borrador", "colegiado", "periodo", "concepto", "monto", "resultado"])
	writer.writerows(filas)
	nombre = f"corte_suscripciones_{now_datetime().strftime('%Y%m%d_%H%M')}.csv"
	frappe.get_doc(
		{
			"doctype": "File",
			"file_name": nombre,
			"is_private": 1,
			"content": salida.getvalue(),
			"attached_to_doctype": "Configuracion de Cobranza",
			"attached_to_name": "Configuracion de Cobranza",
		}
	).insert(ignore_permissions=True)
	print(f"   auditoría: {nombre} (adjunta a Configuración de Cobranza)")
