# Copyright (c) 2024, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_years, getdate, today

from colprocah_colegio.seguros.utils import periodo_en_fecha, validar_periodos


class PolizadeSeguro(Document):
	def validate(self):
		if not self.tabla_renovaciones:
			frappe.throw(_("Registre al menos una vigencia de la póliza."))
		validar_periodos(self.tabla_renovaciones, "fecha_inicio", "fecha_vencimiento", _("Vigencias"))
		self.set_vigencia_actual()
		self.set_estado()

	def on_update(self):
		if self.estado == "Cancelada" and self.has_value_changed("estado"):
			activas = frappe.db.count("Afiliacion de Seguro", {"poliza": self.name, "estado": "Activa"})
			if activas:
				frappe.msgprint(
					_(
						"La póliza tiene {0} afiliaciones activas que se siguen facturando. "
						"Delas de baja o cámbielas a otro plan."
					).format(activas),
					indicator="orange",
				)

	def set_vigencia_actual(self):
		fila = self.vigencia_en_fecha() or self.tabla_renovaciones[0]
		self.vigencia_desde = fila.fecha_inicio
		self.vigencia_hasta = fila.fecha_vencimiento

	def vigencia_en_fecha(self, fecha=None):
		return periodo_en_fecha(self.tabla_renovaciones, "fecha_inicio", "fecha_vencimiento", fecha)

	def estado_calculado(self):
		if self.estado == "Cancelada":
			return "Cancelada"
		ultima = self.tabla_renovaciones[-1]
		return "Vencida" if getdate(ultima.fecha_vencimiento) < getdate(today()) else "Vigente"

	def set_estado(self):
		self.estado = self.estado_calculado()

	@frappe.whitelist()
	def get_siguiente_vigencia(self):
		ultima = self.tabla_renovaciones[-1]
		inicio = add_days(ultima.fecha_vencimiento, 1)
		return {
			"fecha_inicio": inicio,
			"fecha_vencimiento": add_days(add_years(inicio, 1), -1),
			"prima_anual": ultima.prima_anual,
		}

	@frappe.whitelist()
	def renovar(self, fecha_inicio, fecha_vencimiento, prima_anual=None, copiar_condiciones=1):
		"""Add the next vigencia and, optionally, carry every active plan's conditions over to it."""
		self.check_permission("write")
		if self.estado == "Cancelada":
			frappe.throw(_("No se puede renovar una póliza cancelada."))

		self.append(
			"tabla_renovaciones",
			{
				"fecha_inicio": fecha_inicio,
				"fecha_vencimiento": fecha_vencimiento,
				"prima_anual": prima_anual,
			},
		)
		self.save()

		planes = []
		if frappe.utils.cint(copiar_condiciones):
			for nombre in frappe.get_all(
				"Plan de Seguro", filters={"poliza": self.name, "activo": 1}, pluck="name"
			):
				plan = frappe.get_doc("Plan de Seguro", nombre)
				if plan.agregar_condicion(fecha_inicio, fecha_vencimiento):
					plan.save()
					planes.append(nombre)
		return planes


def actualizar_estados():
	"""Daily: move policies whose last vigencia ended to Vencida (and back if renewed)."""
	for nombre in frappe.get_all("Poliza de Seguro", filters={"estado": ["!=", "Cancelada"]}, pluck="name"):
		poliza = frappe.get_doc("Poliza de Seguro", nombre)
		if not poliza.tabla_renovaciones:
			continue
		fila = poliza.vigencia_en_fecha() or poliza.tabla_renovaciones[0]
		valores = {
			"estado": poliza.estado_calculado(),
			"vigencia_desde": fila.fecha_inicio,
			"vigencia_hasta": fila.fecha_vencimiento,
		}
		if any(str(poliza.get(k)) != str(v) for k, v in valores.items()):
			poliza.db_set(valores)
