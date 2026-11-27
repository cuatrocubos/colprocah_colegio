# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

# Fields set by the generator and the cobros; users may only change the priority.
CAMPOS_PROTEGIDOS = (
	"colegiado", "periodo", "origen", "item", "cantidad", "tarifa", "monto", "clave", "monto_facturado",
	"factura",
)


class Cargo(Document):
	def validate(self):
		if not self.is_new() and not self.flags.interno:
			anterior = self.get_doc_before_save()
			cambiados = [c for c in CAMPOS_PROTEGIDOS if str(anterior.get(c)) != str(self.get(c))]
			if cambiados or anterior.estado != self.estado:
				frappe.throw(_("Solo se puede cambiar la prioridad de un cargo."))
		if self.estado == "Anulado":
			self.saldo = 0
			return
		self.saldo = flt(self.monto) - flt(self.monto_facturado)
		if flt(self.monto_facturado) <= 0:
			self.estado = "Pendiente"
		elif self.saldo > 0.005:
			self.estado = "Parcial"
		else:
			self.estado = "Facturado"

	def on_trash(self):
		if self.estado != "Pendiente":
			frappe.throw(_("Solo se pueden eliminar cargos pendientes; anule el cargo en su lugar."))
