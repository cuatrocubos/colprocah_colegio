# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate, today

from colprocah_colegio.seguros.utils import dia_anterior, edad_en_fecha


class AfiliaciondeSeguro(Document):
	def validate(self):
		plan = frappe.get_doc("Plan de Seguro", self.plan)
		self.set_datos_colegiado()
		self.set_datos_plan(plan)
		self.validate_fechas()
		self.validate_plan(plan)
		self.validate_duplicado()
		self.validate_edad(plan)
		self.validate_beneficiarios()
		self.validate_dependientes()
		self.set_condiciones(plan)

	def set_datos_colegiado(self):
		datos = frappe.db.get_value(
			"Customer",
			self.colegiado,
			["customer_name", "numero_colegiacion", "numero_identificacion", "fecha_nacimiento"],
			as_dict=1,
		)
		self.nombre_colegiado = datos.customer_name
		self.numero_colegiacion = datos.numero_colegiacion
		self.numero_identificacion = datos.numero_identificacion
		self.fecha_nacimiento = datos.fecha_nacimiento

	def set_datos_plan(self, plan):
		self.poliza = plan.poliza
		self.aseguradora = plan.aseguradora
		self.tipo_seguro = plan.tipo_seguro
		self.con_dependientes = plan.con_dependientes

	def validate_fechas(self):
		if self.estado == "Activa":
			self.fecha_baja = None
			self.motivo_baja = None
		elif self.fecha_baja and getdate(self.fecha_baja) < getdate(self.fecha_afiliacion):
			frappe.throw(_("La fecha de baja no puede ser anterior a la fecha de afiliación."))
		if cint(self.unidades) < 1:
			frappe.throw(_("Las unidades deben ser al menos 1."))

	def validate_plan(self, plan):
		reactivada = not self.is_new() and self.has_value_changed("estado")
		if self.estado != "Activa" or not (self.is_new() or reactivada):
			return
		if not plan.activo:
			frappe.throw(_("El plan {0} está inactivo y no acepta afiliaciones.").format(frappe.bold(plan.name)))
		if frappe.db.get_value("Poliza de Seguro", plan.poliza, "estado") == "Cancelada":
			frappe.throw(_("La póliza {0} está cancelada.").format(frappe.bold(plan.poliza)))

	def validate_duplicado(self):
		if self.estado != "Activa":
			return
		otra = frappe.db.get_value(
			"Afiliacion de Seguro",
			{"colegiado": self.colegiado, "plan": self.plan, "estado": "Activa", "name": ["!=", self.name]},
			"name",
		)
		if otra:
			frappe.throw(
				_("{0} ya tiene la afiliación activa {1} en este plan. Aumente sus unidades en lugar de crear otra.").format(
					self.nombre_colegiado, frappe.bold(otra)
				)
			)

	def validate_edad(self, plan):
		if not self.is_new() or not plan.edad_maxima_ingreso or frappe.flags.migracion_seguros:
			return
		edad = edad_en_fecha(self.fecha_nacimiento, self.fecha_afiliacion)
		if edad is None:
			frappe.msgprint(
				_("El colegiado no tiene fecha de nacimiento; no se verificó la edad máxima de ingreso."),
				indicator="orange",
				alert=True,
			)
		elif edad > plan.edad_maxima_ingreso:
			frappe.throw(
				_("El colegiado tiene {0} años; la edad máxima de ingreso al plan es {1}.").format(
					edad, plan.edad_maxima_ingreso
				)
			)

	def validate_beneficiarios(self):
		self.total_porcentaje = sum(flt(b.porcentaje) for b in self.beneficiarios)
		if self.beneficiarios and abs(self.total_porcentaje - 100) > 0.01:
			frappe.throw(
				_("Los porcentajes de los beneficiarios suman {0}%; deben sumar 100%.").format(
					flt(self.total_porcentaje, 2)
				)
			)

	def validate_dependientes(self):
		if self.dependientes and not self.con_dependientes:
			frappe.throw(_("El plan {0} no incluye dependientes.").format(frappe.bold(self.plan)))

	def set_condiciones(self, plan):
		fila = plan.condicion_en_fecha() or plan.condiciones[0]
		self.suma_asegurada = flt(fila.suma_asegurada) * cint(self.unidades)
		self.cuota_mensual = flt(fila.cuota_mensual) * cint(self.unidades)


@frappe.whitelist()
def cambiar_plan(afiliacion, nuevo_plan, fecha=None):
	"""Move an active afiliación to another plan: the old one is dado de baja the day before."""
	fecha = getdate(fecha or today())
	actual = frappe.get_doc("Afiliacion de Seguro", afiliacion)
	actual.check_permission("write")
	if actual.estado != "Activa":
		frappe.throw(_("Solo se puede cambiar de plan una afiliación activa."))
	if nuevo_plan == actual.plan:
		frappe.throw(_("Seleccione un plan distinto al actual."))
	if fecha <= getdate(actual.fecha_afiliacion):
		frappe.throw(_("La fecha del cambio debe ser posterior a la fecha de afiliación."))

	plan = frappe.get_doc("Plan de Seguro", nuevo_plan)
	nueva = frappe.copy_doc(actual)
	nueva.update(
		{
			"plan": nuevo_plan,
			"fecha_afiliacion": fecha,
			"estado": "Activa",
			"afiliacion_anterior": actual.name,
			"observaciones": None,
		}
	)
	if plan.tipo_seguro != actual.tipo_seguro:
		nueva.set("beneficiarios", [])
	if not plan.con_dependientes:
		nueva.set("dependientes", [])

	actual.update(
		{
			"estado": "Dada de Baja",
			"fecha_baja": dia_anterior(fecha, actual.fecha_afiliacion),
			"motivo_baja": "Cambio de Plan",
		}
	)
	actual.save()
	nueva.insert()
	return nueva.name
