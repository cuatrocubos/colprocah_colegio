# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

from collections import defaultdict

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from colprocah_colegio.cobranza.cobros import (
	PRECISION,
	cargos_abiertos,
	crear_facturas,
	crear_pago,
	distribuir,
	fila_aplicacion,
	validar_fecha,
)
from colprocah_colegio.cobranza.generador import get_config

# Employer batches create two documents per colegiado; above this they are processed in background.
LIMITE_EN_LINEA = 15


class Cobro(Document):
	def validate(self):
		self.set_company_y_cuenta()
		validar_fecha(self.fecha)
		self.set_colegiados()
		self.set_aplicaciones()
		self.set_totales()

	def set_company_y_cuenta(self):
		self.company = self.company or get_config().company
		self.cuenta = frappe.db.get_value(
			"Mode of Payment Account", {"parent": self.mode_of_payment, "company": self.company}, "default_account"
		)
		if not self.cuenta:
			frappe.throw(
				_("El modo de pago {0} no tiene cuenta para {1}.").format(self.mode_of_payment, self.company)
			)

	def set_colegiados(self):
		if self.tipo_pagador == "Colegiado":
			if not self.colegiados:
				self.append("colegiados", {"colegiado": self.pagador, "monto": self.monto_recibido})
			if any(c.colegiado != self.pagador for c in self.colegiados):
				frappe.throw(_("Un cobro pagado por el colegiado solo puede aplicarse a él mismo."))

		vistos = set()
		for c in self.colegiados:
			if c.colegiado in vistos:
				frappe.throw(_("Fila {0}: {1} está repetido.").format(c.idx, c.colegiado))
			vistos.add(c.colegiado)
			datos = frappe.db.get_value(
				"Customer", c.colegiado, ["customer_name", "numero_colegiacion"], as_dict=1
			)
			c.nombre_colegiado, c.numero_colegiacion = datos.customer_name, datos.numero_colegiacion
			c.pendiente = flt(sum(flt(x.saldo) for x in cargos_abiertos(c.colegiado)), PRECISION)

	def set_aplicaciones(self):
		"""Rebuild the application: automatic rows from the rules, manual rows kept and checked."""
		anteriores = defaultdict(list)
		for a in self.aplicaciones:
			anteriores[a.colegiado].append(a)

		filas = []
		for c in self.colegiados:
			if not flt(c.monto):
				continue
			if c.manual:
				propias = self.validar_manual(c, anteriores.get(c.colegiado, []))
			else:
				propias, restante = distribuir(c.colegiado, c.monto)
				if restante > 0:
					frappe.throw(
						_(
							"{0} paga {1} pero solo tiene {2} pendiente. No se reciben pagos adelantados."
						).format(
							c.nombre_colegiado,
							frappe.format(c.monto, "Currency"),
							frappe.format(c.pendiente, "Currency"),
						)
					)
			filas += propias
		self.set("aplicaciones", filas)

	def validar_manual(self, c, filas):
		abiertos = {x.name: x for x in cargos_abiertos(c.colegiado)}
		salida, total = [], 0
		for f in filas:
			if not flt(f.monto):
				continue
			cargo = abiertos.get(f.cargo)
			if not cargo:
				frappe.throw(_("{0}: el cargo {1} ya no está pendiente.").format(c.nombre_colegiado, f.cargo))
			if flt(f.monto, PRECISION) > flt(cargo.saldo, PRECISION):
				frappe.throw(
					_("{0}: se aplican {1} al cargo {2}, que tiene saldo {3}.").format(
						c.nombre_colegiado,
						frappe.format(f.monto, "Currency"),
						cargo.descripcion,
						frappe.format(cargo.saldo, "Currency"),
					)
				)
			salida.append(fila_aplicacion(c.colegiado, cargo, f.monto))
			total += flt(f.monto)
		if abs(flt(total, PRECISION) - flt(c.monto, PRECISION)) > 0.009:
			frappe.throw(
				_("{0}: la aplicación manual suma {1} y el monto pagado es {2}.").format(
					c.nombre_colegiado, frappe.format(total, "Currency"), frappe.format(c.monto, "Currency")
				)
			)
		return salida

	def set_totales(self):
		self.total_aplicado = flt(sum(flt(c.monto) for c in self.colegiados), PRECISION)
		self.diferencia = flt(flt(self.monto_recibido) - self.total_aplicado, PRECISION)

	def before_submit(self):
		if not self.aplicaciones:
			frappe.throw(_("El cobro no se aplica a ningún cargo."))
		if abs(self.diferencia) > 0.009:
			frappe.throw(
				_("El monto recibido no coincide con lo aplicado (diferencia {0}).").format(
					frappe.format(self.diferencia, "Currency")
				)
			)
		# lock the cargos: another cobro may have taken them since this one was saved
		for a in self.aplicaciones:
			estado, saldo = frappe.db.get_value("Cargo", a.cargo, ["estado", "saldo"], for_update=True)
			if estado not in ("Pendiente", "Parcial") or flt(a.monto, PRECISION) > flt(saldo, PRECISION):
				frappe.throw(
					_("El cargo {0} cambió desde que se guardó el cobro; guárdelo de nuevo.").format(a.cargo)
				)

	@frappe.whitelist()
	def submit(self):
		if len(self.colegiados) > LIMITE_EN_LINEA:
			self.queue_action("submit", timeout=4 * 3600)
		else:
			return self._submit()

	@frappe.whitelist()
	def cancel(self):
		if len(self.colegiados) > LIMITE_EN_LINEA:
			self.queue_action("cancel", timeout=4 * 3600)
		else:
			return self._cancel()

	def on_submit(self):
		por_colegiado = defaultdict(list)
		for a in self.aplicaciones:
			por_colegiado[a.colegiado].append(a)
		for c in self.colegiados:
			filas = por_colegiado.get(c.colegiado)
			if not filas:
				continue
			facturas = crear_facturas(self, c.colegiado, filas)
			pago = crear_pago(self, c, facturas)
			c.db_set({"facturas": ", ".join(si.name for si in facturas), "pago": pago.name})

	def on_cancel(self):
		self.ignore_linked_doctypes = ("Sales Invoice", "Payment Entry", "GL Entry", "Payment Ledger Entry")
		for nombre in frappe.get_all(
			"Payment Entry", filters={"cobro": self.name, "docstatus": 1}, pluck="name"
		):
			frappe.get_doc("Payment Entry", nombre).cancel()
		for nombre in frappe.get_all(
			"Sales Invoice", filters={"cobro": self.name, "docstatus": 1}, pluck="name"
		):
			frappe.get_doc("Sales Invoice", nombre).cancel()
