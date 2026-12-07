# Copyright (c) 2026, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate

ESTADOS_CON_PAGO = ("Aprobado", "Pagado")


class ReclamodeSeguro(Document):
	def validate(self):
		afiliacion = frappe.get_doc("Afiliacion de Seguro", self.afiliacion)
		self.set_datos_afiliacion(afiliacion)
		self.validate_fechas(afiliacion)
		self.set_totales()
		self.validate_pagos()

	def set_datos_afiliacion(self, afiliacion):
		for campo in (
			"colegiado",
			"nombre_colegiado",
			"numero_colegiacion",
			"plan",
			"poliza",
			"aseguradora",
			"tipo_seguro",
		):
			self.set(campo, afiliacion.get(campo))
		plan = frappe.get_doc("Plan de Seguro", afiliacion.plan)
		fila = plan.condicion_en_fecha(self.fecha_siniestro) or plan.condiciones[0]
		self.suma_asegurada = flt(fila.suma_asegurada) * cint(afiliacion.unidades)

	def validate_fechas(self, afiliacion):
		siniestro = getdate(self.fecha_siniestro)
		if siniestro < getdate(afiliacion.fecha_afiliacion):
			frappe.msgprint(
				_("El siniestro es anterior a la fecha de afiliación ({0}).").format(
					frappe.format(afiliacion.fecha_afiliacion, "Date")
				),
				indicator="orange",
				alert=True,
			)
		elif afiliacion.fecha_baja and siniestro > getdate(afiliacion.fecha_baja):
			frappe.msgprint(
				_("El siniestro es posterior a la baja de la afiliación ({0}).").format(
					frappe.format(afiliacion.fecha_baja, "Date")
				),
				indicator="orange",
				alert=True,
			)
		if self.fecha_presentacion and getdate(self.fecha_presentacion) < siniestro:
			frappe.throw(_("La fecha de presentación no puede ser anterior al siniestro."))

	def set_totales(self):
		self.total_pagado = sum(flt(p.monto) for p in self.pagos if p.fecha_pago)
		self.saldo_pendiente = flt(self.monto_aprobado) - flt(self.total_pagado)

	def validate_pagos(self):
		if self.estado not in ESTADOS_CON_PAGO:
			if self.pagos:
				frappe.throw(_("Solo se registran pagos en reclamos aprobados."))
			return

		total = sum(flt(p.monto) for p in self.pagos)
		if total - flt(self.monto_aprobado) > 0.01:
			frappe.throw(
				_("Los pagos suman {0}, más que el monto aprobado {1}.").format(
					frappe.format(total, "Currency"), frappe.format(self.monto_aprobado, "Currency")
				)
			)

		pagado = self.pagos and all(p.fecha_pago for p in self.pagos) and abs(self.saldo_pendiente) <= 0.01
		if self.estado == "Aprobado" and pagado:
			self.estado = "Pagado"
		elif self.estado == "Pagado" and not pagado:
			frappe.throw(
				_("Para marcar el reclamo como Pagado, registre pagos con fecha por el total aprobado.")
			)


@frappe.whitelist()
def get_beneficiarios(reclamo):
	"""Suggested payment rows: the afiliación's beneficiaries, or the colegiado for medical claims."""
	doc = frappe.get_doc("Reclamo de Seguro", reclamo)
	doc.check_permission("read")
	afiliacion = frappe.get_doc("Afiliacion de Seguro", doc.afiliacion)
	monto = flt(doc.monto_aprobado)

	if doc.tipo_siniestro == "Fallecimiento" and afiliacion.beneficiarios:
		filas = [
			{
				"beneficiario": b.nombre_completo,
				"parentesco": b.parentesco,
				"numero_identificacion": b.numero_identificacion,
				"porcentaje": b.porcentaje,
				"monto": flt(monto * flt(b.porcentaje) / 100, 2),
			}
			for b in afiliacion.beneficiarios
		]
		if filas:
			filas[-1]["monto"] = flt(monto - sum(f["monto"] for f in filas[:-1]), 2)
		return filas

	return [
		{
			"beneficiario": afiliacion.nombre_colegiado,
			"numero_identificacion": afiliacion.numero_identificacion,
			"porcentaje": 100,
			"monto": monto,
		}
	]


@frappe.whitelist()
def dar_de_baja_por_fallecimiento(reclamo):
	"""Close every active afiliación of the deceased colegiado (stops billing their seguros)."""
	doc = frappe.get_doc("Reclamo de Seguro", reclamo)
	if doc.tipo_siniestro != "Fallecimiento":
		frappe.throw(_("Solo aplica a reclamos por fallecimiento."))

	cerradas = []
	for nombre in frappe.get_all(
		"Afiliacion de Seguro", filters={"colegiado": doc.colegiado, "estado": "Activa"}, pluck="name"
	):
		afiliacion = frappe.get_doc("Afiliacion de Seguro", nombre)
		afiliacion.check_permission("write")
		fecha = max(getdate(doc.fecha_siniestro), getdate(afiliacion.fecha_afiliacion))
		afiliacion.update(
			{
				"estado": "Dada de Baja",
				"fecha_baja": fecha,
				"motivo_baja": "Fallecimiento",
				"observaciones": _("Baja por el reclamo {0}.").format(doc.name),
			}
		)
		afiliacion.save()
		cerradas.append(nombre)
	return cerradas
