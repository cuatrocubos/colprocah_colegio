"""Collections: a payment received is applied to pending cargos and only then invoiced.

Each colegiado's amount goes to the oldest period first and, within a period, by the cargo's
priority. On submit every colegiado gets one Sales Invoice per period paid (dated the payment
day) and one Payment Entry for them, so the FAM loan repayments keep coming from fam_cobros.
A cargo's billed amount is always recomputed from its submitted invoice lines.
"""

import re
from collections import OrderedDict, defaultdict

import frappe
from frappe import _
from frappe.utils import flt, getdate

from colprocah_colegio.cobranza.generador import (
	ESTADOS_ABIERTOS,
	PRESTAMOS_CERRADOS,
	get_config,
	rango_periodo,
)

PRECISION = 2


# ---------------------------------------------------------------- open cargos


def cargos_abiertos(colegiado):
	"""Open cargos in application order: oldest period, then priority, due date and creation.

	Installments of loans already closed in Lending are left out (early payoffs are done there)."""
	cerrados = {
		p.name
		for p in frappe.get_all(
			"Loan",
			filters={"applicant_type": "Customer", "applicant": colegiado},
			fields=["name", "status", "docstatus"],
		)
		if p.docstatus == 2 or p.status in PRESTAMOS_CERRADOS
	}
	cargos = frappe.get_all(
		"Cargo",
		filters={"colegiado": colegiado, "estado": ["in", ESTADOS_ABIERTOS]},
		fields=["name", "periodo", "origen", "descripcion", "prioridad", "saldo", "item", "prestamo",
			"fecha_vencimiento"],
		order_by="periodo asc, prioridad asc, fecha_vencimiento asc, creation asc",
	)
	return [c for c in cargos if not (c.prestamo and c.prestamo in cerrados)]


def distribuir(colegiado, monto):
	"""Rows applying `monto` to the colegiado's open cargos; the leftover is returned too."""
	restante = flt(monto, PRECISION)
	filas = []
	for c in cargos_abiertos(colegiado):
		if restante <= 0:
			break
		aplicado = min(restante, flt(c.saldo, PRECISION))
		filas.append(fila_aplicacion(colegiado, c, aplicado))
		restante = flt(restante - aplicado, PRECISION)
	return filas, restante


def fila_aplicacion(colegiado, cargo, monto):
	return {
		"colegiado": colegiado,
		"cargo": cargo.name,
		"periodo": cargo.periodo,
		"origen": cargo.origen,
		"descripcion": cargo.descripcion,
		"prioridad": cargo.prioridad,
		"saldo": cargo.saldo,
		"monto": flt(monto, PRECISION),
		"item": cargo.item,
		"prestamo": cargo.prestamo,
	}


@frappe.whitelist()
def get_cargos_abiertos(colegiado):
	frappe.has_permission("Cargo", "read", throw=True)
	return cargos_abiertos(colegiado)


# ---------------------------------------------------------------- loading colegiados


@frappe.whitelist()
def colegiados_de_empresa(empresa, sugerencia="Período actual"):
	"""Colegiados working at `empresa` with open cargos, with a suggested amount each."""
	frappe.has_permission("Cobro", "create", throw=True)
	from colprocah_colegio.cobranza.generador import periodo_de

	actual = periodo_de()
	filas = frappe.db.sql(
		"""select c.colegiado, sum(c.saldo) pendiente,
			sum(case when c.periodo = %(actual)s then c.saldo else 0 end) del_periodo
		from tabCargo c join tabCustomer cu on cu.name = c.colegiado
		where cu.lugar_trabajo = %(empresa)s and c.estado in %(abiertos)s
		group by c.colegiado order by max(c.nombre_colegiado)""",
		{"empresa": empresa, "actual": actual, "abiertos": ESTADOS_ABIERTOS},
		as_dict=1,
	)
	for f in filas:
		f.monto = {"Período actual": f.del_periodo, "Todo lo pendiente": f.pendiente}.get(sugerencia, 0)
	return filas


@frappe.whitelist()
def leer_planilla(file_url):
	"""Read an employer's list (Excel or CSV) with a colegiado column and an amount column.

	The colegiado is matched by código de colegiación, número de identificación or customer ID."""
	frappe.has_permission("Cobro", "create", throw=True)
	filas = leer_archivo(file_url)
	if not filas:
		frappe.throw(_("El archivo está vacío."))

	encabezado, datos = buscar_encabezado(filas)
	col_id = buscar_columna(encabezado, ("codigo", "colegiacion", "colegiado", "identidad", "identificacion",
		"dni", "cliente", "customer"))
	col_monto = buscar_columna(encabezado, ("monto", "valor", "importe", "deduccion", "total", "pago"))
	if col_id is None or col_monto is None:
		frappe.throw(
			_("No se encontraron las columnas del colegiado (código, identidad) y del monto en el archivo.")
		)

	resultado, no_encontrados = OrderedDict(), []
	for numero, fila in enumerate(datos, start=2):
		if col_id >= len(fila) or not str(fila[col_id] or "").strip():
			continue
		clave = str(fila[col_id]).strip()
		monto = flt(str(fila[col_monto] if col_monto < len(fila) else 0).replace(",", "").replace("L", ""))
		colegiado = buscar_colegiado(clave)
		if not colegiado:
			no_encontrados.append(f"{_('Fila')} {numero}: {clave} ({frappe.format(monto, 'Currency')})")
			continue
		resultado[colegiado] = flt(resultado.get(colegiado, 0) + monto, PRECISION)
	return {
		"filas": [{"colegiado": c, "monto": m} for c, m in resultado.items()],
		"no_encontrados": no_encontrados,
	}


def leer_archivo(file_url):
	from frappe.utils.csvutils import read_csv_content
	from frappe.utils.xlsxutils import read_xls_file_from_attached_file, read_xlsx_file_from_attached_file

	archivo = frappe.get_doc("File", {"file_url": file_url})
	contenido = archivo.get_content()
	nombre = (archivo.file_name or file_url).lower()
	if nombre.endswith(".xlsx"):
		return read_xlsx_file_from_attached_file(fcontent=contenido)
	if nombre.endswith(".xls"):
		return read_xls_file_from_attached_file(contenido)
	if isinstance(contenido, bytes):
		contenido = contenido.decode("utf-8-sig", errors="replace")
	return read_csv_content(contenido)


def normalizar(texto):
	texto = str(texto or "").lower().strip()
	for a, b in zip("áéíóúñ", "aeioun"):
		texto = texto.replace(a, b)
	return re.sub(r"[^a-z0-9]", "", texto)


def buscar_encabezado(filas):
	for i, fila in enumerate(filas[:10]):
		if any(normalizar(c) in ("monto", "valor", "importe", "total") or "monto" in normalizar(c) for c in fila):
			return [normalizar(c) for c in fila], filas[i + 1 :]
	return [normalizar(c) for c in filas[0]], filas[1:]


def buscar_columna(encabezado, palabras):
	for palabra in palabras:
		for i, columna in enumerate(encabezado):
			if palabra in columna:
				return i
	return None


def buscar_colegiado(clave):
	if frappe.db.exists("Customer", clave):
		return clave
	for campo in ("numero_colegiacion", "numero_identificacion"):
		nombre = frappe.db.get_value("Customer", {campo: clave}, "name")
		if nombre:
			return nombre
	solo_digitos = re.sub(r"\D", "", clave)
	if len(solo_digitos) >= 8:
		nombre = frappe.db.sql(
			"""select name from tabCustomer
			where replace(replace(numero_identificacion, '-', ''), ' ', '') = %s limit 1""",
			solo_digitos,
		)
		if nombre:
			return nombre[0][0]
	return None


# ---------------------------------------------------------------- invoices and payments


def crear_facturas(cobro, colegiado, filas):
	"""One submitted Sales Invoice per period paid."""
	cfg = get_config()
	codigo = frappe.db.get_value("Customer", colegiado, "numero_colegiacion")
	por_periodo = defaultdict(list)
	for f in filas:
		por_periodo[f.periodo].append(f)

	facturas = []
	for periodo in sorted(por_periodo):
		si = frappe.new_doc("Sales Invoice")
		si.update(
			{
				"company": cobro.company,
				"customer": colegiado,
				"posting_date": cobro.fecha,
				"set_posting_time": 1,
				"due_date": cobro.fecha,
				"tipo_comprobante": cfg.tipo_comprobante or "Recibo",
				"custom_original_posting_date": rango_periodo(periodo)[0],
				"numero_colegiacion": codigo,
				"cobro": cobro.name,
				"disable_rounded_total": 1,
				"ignore_pricing_rule": 1,
				"remarks": _("Cobro {0} — {1}").format(cobro.name, cobro.nombre_pagador),
			}
		)
		for f in por_periodo[periodo]:
			parcial = flt(f.monto, PRECISION) < flt(f.saldo, PRECISION)
			si.append(
				"items",
				{
					"item_code": f.item,
					"qty": 1,
					"rate": f.monto,
					"description": f.descripcion + (_(" (abono)") if parcial else ""),
					"cargo": f.cargo,
					"prestamo_fam": f.prestamo,
				},
			)
		si.set_missing_values()
		for item in si.items:
			# the applied amount is the price: no price-list discount on partial payments
			item.price_list_rate = item.rate
			item.discount_percentage = 0
			item.discount_amount = 0
		si.insert()
		si.submit()
		for f in por_periodo[periodo]:
			f.db_set("factura", si.name)
		facturas.append(si)
	return facturas


def crear_pago(cobro, fila, facturas):
	from erpnext.accounts.party import get_party_account

	total = flt(sum(flt(si.outstanding_amount) for si in facturas), PRECISION)
	if abs(total - flt(fila.monto, PRECISION)) > 0.009:
		frappe.throw(
			_("{0}: las facturas suman {1} y el monto pagado es {2}. Revise los impuestos de los conceptos.").format(
				fila.nombre_colegiado, frappe.format(total, "Currency"), frappe.format(fila.monto, "Currency")
			)
		)

	pe = frappe.new_doc("Payment Entry")
	pe.update(
		{
			"payment_type": "Receive",
			"company": cobro.company,
			"posting_date": cobro.fecha,
			"mode_of_payment": cobro.mode_of_payment,
			"party_type": "Customer",
			"party": fila.colegiado,
			"paid_from": get_party_account("Customer", fila.colegiado, cobro.company),
			"paid_to": cobro.cuenta,
			"paid_amount": total,
			"received_amount": total,
			"source_exchange_rate": 1,
			"target_exchange_rate": 1,
			"reference_no": cobro.referencia or cobro.name,
			"reference_date": cobro.fecha_referencia or cobro.fecha,
			"cobro": cobro.name,
			"numero_colegiacion": frappe.db.get_value("Customer", fila.colegiado, "numero_colegiacion"),
			"remarks": _("Cobro {0} — pagado por {1}, referencia {2}").format(
				cobro.name, cobro.nombre_pagador, cobro.referencia or "—"
			),
		}
	)
	for si in facturas:
		pe.append(
			"references",
			{
				"reference_doctype": "Sales Invoice",
				"reference_name": si.name,
				"total_amount": si.grand_total,
				"outstanding_amount": si.outstanding_amount,
				"allocated_amount": si.outstanding_amount,
			},
		)
	pe.setup_party_account_field()
	pe.set_missing_values()
	pe.insert()
	pe.submit()
	return pe


# ---------------------------------------------------------------- billed amounts


def recalcular_cargos(cargos):
	"""Billed amount of each cargo = its lines on submitted invoices."""
	for nombre in set(filter(None, cargos)):
		facturado = frappe.db.sql(
			"""select sum(sii.amount), max(si.name) from `tabSales Invoice Item` sii
			join `tabSales Invoice` si on si.name = sii.parent
			where sii.cargo = %s and si.docstatus = 1""",
			nombre,
		)[0]
		doc = frappe.get_doc("Cargo", nombre)
		if doc.estado == "Anulado":
			continue
		if flt(doc.monto_facturado, PRECISION) == flt(facturado[0], PRECISION) and doc.factura == facturado[1]:
			continue
		doc.monto_facturado = flt(facturado[0], PRECISION)
		doc.factura = facturado[1]
		doc.flags.interno = True
		doc.flags.ignore_permissions = True
		doc.save()


def recalcular_cargos_de_factura(doc, method=None):
	"""Sales Invoice submit/cancel: keep its cargos' billed amount and status right."""
	recalcular_cargos([row.get("cargo") for row in doc.items])


def validar_fecha(fecha):
	if getdate(fecha) > getdate(frappe.utils.today()):
		frappe.throw(_("La fecha de pago no puede ser futura."))
