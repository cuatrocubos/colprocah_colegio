# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

from collections import defaultdict

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from colprocah_colegio.cobranza.generador import ESTADOS_ABIERTOS, PRESTAMOS_CERRADOS, nombre_periodo


class CuentadelColegiado(Document):
	def validate(self):
		datos = frappe.db.get_value(
			"Customer",
			self.colegiado,
			["customer_name", "numero_colegiacion", "condicion", "lugar_trabajo"],
			as_dict=1,
		)
		self.nombre_colegiado = datos.customer_name
		self.numero_colegiacion = datos.numero_colegiacion
		self.condicion = datos.condicion
		self.lugar_trabajo = datos.lugar_trabajo
		self.validate_cargos_programados()
		self.total_pendiente = flt(
			frappe.db.sql(
				"select sum(saldo) from tabCargo where colegiado=%s and estado in %s",
				(self.colegiado, ESTADOS_ABIERTOS),
			)[0][0]
		)

	def validate_cargos_programados(self):
		activos = defaultdict(list)
		for row in self.cargos_programados:
			if row.frecuencia == "Única":
				row.hasta = None
				row.mes = None
			elif row.hasta and getdate(row.hasta) < getdate(row.desde):
				frappe.throw(_("Fila {0}: la fecha Hasta es anterior a Desde.").format(row.idx))
			if row.frecuencia != "Anual":
				row.mes = None
			if row.activo and row.frecuencia != "Única":
				activos[(row.item, row.frecuencia, row.mes)].append(row)

		for filas in activos.values():
			filas.sort(key=lambda r: getdate(r.desde))
			for anterior, siguiente in zip(filas, filas[1:]):
				if not anterior.hasta or getdate(anterior.hasta) >= getdate(siguiente.desde):
					frappe.throw(
						_("Filas {0} y {1}: el concepto {2} se cobraría dos veces en el mismo período. "
						"Use la cantidad o cierre la fila anterior.").format(anterior.idx, siguiente.idx, siguiente.item)
					)


@frappe.whitelist()
def get_resumen(colegiado):
	"""Read-only view for the Cuenta form: seguros, FAM loans and open cargos by period."""
	frappe.has_permission("Cuenta del Colegiado", "read", colegiado, throw=True)

	seguros = frappe.get_all(
		"Afiliacion de Seguro",
		filters={"colegiado": colegiado, "estado": "Activa"},
		fields=["name", "plan", "poliza", "unidades", "cuota_mensual", "suma_asegurada", "fecha_afiliacion"],
		order_by="fecha_afiliacion",
	)

	numero = "numero_prestamo" if frappe.get_meta("Loan").has_field("numero_prestamo") else "name"
	prestamos = frappe.get_all(
		"Loan",
		filters={
			"applicant_type": "Customer",
			"applicant": colegiado,
			"docstatus": 1,
			"status": ["not in", PRESTAMOS_CERRADOS],
		},
		fields=["name", f"{numero} as numero", "loan_amount", "status", "monthly_repayment_amount",
			"repayment_start_date"],
	)
	for p in prestamos:
		proxima = frappe.db.sql(
			"""select rs.payment_date, rs.total_payment, rs.balance_loan_amount
			from `tabLoan Repayment Schedule` lrs join `tabRepayment Schedule` rs on rs.parent = lrs.name
			where lrs.loan = %s and lrs.docstatus = 1 and lrs.status = 'Active' and rs.payment_date >= curdate()
			order by rs.payment_date limit 1""",
			p.name,
			as_dict=1,
		)
		p.proxima = proxima[0] if proxima else None

	filas = frappe.get_all(
		"Cargo",
		filters={"colegiado": colegiado, "estado": ["in", ESTADOS_ABIERTOS]},
		fields=["periodo", "origen", "saldo"],
		order_by="periodo",
	)
	periodos = {}
	for c in filas:
		p = periodos.setdefault(
			c.periodo,
			{"periodo": c.periodo, "nombre": nombre_periodo(c.periodo), "Cuota": 0, "Seguro": 0, "Préstamo": 0,
				"Mora": 0, "total": 0},
		)
		p[c.origen] += flt(c.saldo)
		p["total"] += flt(c.saldo)

	return {"seguros": seguros, "prestamos": prestamos, "periodos": list(periodos.values())}
