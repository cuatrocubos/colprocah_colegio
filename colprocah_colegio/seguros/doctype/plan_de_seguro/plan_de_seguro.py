# Copyright (c) 2024, Cuatrocubos Soluciones and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, getdate

from colprocah_colegio.seguros.utils import periodo_en_fecha, validar_periodos


class PlandeSeguro(Document):
	def validate(self):
		if not self.condiciones:
			frappe.throw(_("Registre las condiciones (suma asegurada y cuota) de al menos una vigencia."))
		validar_periodos(self.condiciones, "fecha_desde", "fecha_hasta", _("Condiciones"))
		poliza = frappe.db.get_value("Poliza de Seguro", self.poliza, ["aseguradora", "tipo_seguro"], as_dict=1)
		self.aseguradora, self.tipo_seguro = poliza.aseguradora, poliza.tipo_seguro
		if self.tipo_seguro != "Gastos Medicos":
			self.con_dependientes = 0
		self.validate_item()
		self.set_price_list()
		self.set_condiciones_vigentes()

	def on_update(self):
		self.sync_item_prices()
		actualizar_afiliaciones(self)

	def validate_item(self):
		if not self.activo:
			return
		otro = frappe.db.get_value(
			"Plan de Seguro", {"item": self.item, "activo": 1, "name": ["!=", self.name]}, "name"
		)
		if otro:
			frappe.throw(
				_("El artículo {0} ya se cobra con el plan activo {1}. Cada plan activo usa su propio artículo.").format(
					frappe.bold(self.item), frappe.bold(otro)
				)
			)

	def set_price_list(self):
		self.price_list = frappe.db.get_single_value(
			"Configuracion de Cobranza", "price_list"
		) or frappe.db.get_single_value("Selling Settings", "selling_price_list")

	def condicion_en_fecha(self, fecha=None):
		return periodo_en_fecha(self.condiciones, "fecha_desde", "fecha_hasta", fecha)

	def set_condiciones_vigentes(self):
		fila = self.condicion_en_fecha() or self.condiciones[0]
		self.suma_asegurada = fila.suma_asegurada
		self.cuota_mensual = fila.cuota_mensual
		self.vigencia_desde = fila.fecha_desde
		self.vigencia_hasta = fila.fecha_hasta

	def agregar_condicion(self, fecha_desde, fecha_hasta):
		"""Carry the latest conditions over to a new vigencia. Returns False when one already starts then."""
		if any(getdate(c.fecha_desde) == getdate(fecha_desde) for c in self.condiciones):
			return False
		ultima = sorted(self.condiciones, key=lambda c: getdate(c.fecha_desde))[-1]
		self.append(
			"condiciones",
			{
				"fecha_desde": fecha_desde,
				"fecha_hasta": fecha_hasta,
				"suma_asegurada": ultima.suma_asegurada,
				"cuota_mensual": ultima.cuota_mensual,
			},
		)
		return True

	def sync_item_prices(self):
		"""Publish each vigencia's cuota as an Item Price valid for that period.

		Manual invoices pick the price by date. Prices this plan did not create are closed
		the day before its first vigencia, or removed when they start inside it."""
		if not self.price_list:
			return
		nota = f"Plan de Seguro: {self.name}"
		inicio = getdate(self.condiciones[0].fecha_desde)
		por_fecha = {getdate(c.fecha_desde): c for c in self.condiciones}

		precios = frappe.get_all(
			"Item Price",
			filters={"item_code": self.item, "price_list": self.price_list},
			or_filters=[["customer", "is", "not set"], ["customer", "=", ""]],
			fields=["name", "valid_from", "valid_upto", "price_list_rate", "note"],
		)
		propios = {}
		for p in precios:
			desde = getdate(p.valid_from) if p.valid_from else None
			if p.note == nota and desde in por_fecha and desde not in propios:
				propios[desde] = p
			elif p.note == nota:
				frappe.delete_doc("Item Price", p.name, ignore_permissions=True)
			elif desde and desde >= inicio:
				frappe.delete_doc("Item Price", p.name, ignore_permissions=True)
			elif not p.valid_upto or getdate(p.valid_upto) >= inicio:
				frappe.db.set_value("Item Price", p.name, "valid_upto", add_days(inicio, -1))

		for desde, cond in por_fecha.items():
			p = propios.get(desde)
			if p:
				hasta = getdate(p.valid_upto) if p.valid_upto else None
				if flt(p.price_list_rate) != flt(cond.cuota_mensual) or hasta != getdate(cond.fecha_hasta):
					frappe.db.set_value(
						"Item Price",
						p.name,
						{"price_list_rate": cond.cuota_mensual, "valid_upto": cond.fecha_hasta},
					)
				continue
			frappe.get_doc(
				{
					"doctype": "Item Price",
					"item_code": self.item,
					"price_list": self.price_list,
					"price_list_rate": cond.cuota_mensual,
					"valid_from": cond.fecha_desde,
					"valid_upto": cond.fecha_hasta,
					"note": nota,
				}
			).insert(ignore_permissions=True)


def actualizar_afiliaciones(plan, fecha=None):
	"""Refresh suma asegurada and cuota shown on the plan's active afiliaciones."""
	fila = plan.condicion_en_fecha(fecha) or plan.condiciones[0]
	frappe.db.sql(
		"""update `tabAfiliacion de Seguro`
		set suma_asegurada = %(suma)s * unidades, cuota_mensual = %(cuota)s * unidades
		where plan = %(plan)s and estado = 'Activa'
			and (suma_asegurada != %(suma)s * unidades or cuota_mensual != %(cuota)s * unidades)""",
		{"suma": flt(fila.suma_asegurada), "cuota": flt(fila.cuota_mensual), "plan": plan.name},
	)


def actualizar_condiciones_vigentes():
	"""Daily: a new vigencia starting today changes the plan's current conditions."""
	for nombre in frappe.get_all("Plan de Seguro", pluck="name"):
		plan = frappe.get_doc("Plan de Seguro", nombre)
		if not plan.condiciones:
			continue
		antes = (plan.suma_asegurada, plan.cuota_mensual, plan.vigencia_desde, plan.vigencia_hasta)
		plan.set_condiciones_vigentes()
		despues = (plan.suma_asegurada, plan.cuota_mensual, plan.vigencia_desde, plan.vigencia_hasta)
		if [str(v) for v in antes] != [str(v) for v in despues]:
			plan.db_set(
				{
					"suma_asegurada": plan.suma_asegurada,
					"cuota_mensual": plan.cuota_mensual,
					"vigencia_desde": plan.vigencia_desde,
					"vigencia_hasta": plan.vigencia_hasta,
				}
			)
		actualizar_afiliaciones(plan)
