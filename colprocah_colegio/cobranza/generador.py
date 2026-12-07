"""Monthly cargos of each colegiado: what they owe per period, kept outside the accounting.

Cargos come from three sources: the manual charges of the Cuenta del Colegiado, the active
Afiliaciones de Seguro and the installments of FAM loans. Generation is idempotent (each cargo
has a unique `clave`) and never creates periods after the current one: COLPROCAH does not
receive advance payments. Late fees (mora) are generated from overdue cargos when enabled.
"""

import calendar
from datetime import date

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, today

MESES = [
	"Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
	"Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]
ESTADOS_ABIERTOS = ("Pendiente", "Parcial")
PRESTAMOS_CERRADOS = ("Closed", "Written Off", "Settled", "Draft", "Sanctioned", "Loan Closure Requested")
CONDICIONES_NO_FACTURABLES = ("Inactivo", "Retirado", "Fallecido")


# ---------------------------------------------------------------- periods


def periodo_de(fecha=None):
	fecha = getdate(fecha or today())
	return f"{fecha.year:04d}-{fecha.month:02d}"


def rango_periodo(periodo):
	anio, mes = (int(x) for x in periodo.split("-"))
	return date(anio, mes, 1), date(anio, mes, calendar.monthrange(anio, mes)[1])


def nombre_periodo(periodo):
	inicio, _fin = rango_periodo(periodo)
	return f"{MESES[inicio.month - 1]} {inicio.year}"


def validar_periodo(periodo):
	try:
		rango_periodo(periodo)
	except Exception:
		frappe.throw(_("Período inválido {0}; use AAAA-MM.").format(periodo))
	if periodo > periodo_de():
		frappe.throw(_("No se generan cargos de períodos futuros ({0}).").format(periodo))


# ---------------------------------------------------------------- settings


def get_config():
	cfg = frappe.get_cached_doc("Configuracion de Cobranza")
	cfg.company = cfg.company or frappe.defaults.get_global_default("company")
	cfg.condiciones = {c.condicion for c in cfg.condiciones_facturables} or set(
		frappe.get_meta("Customer").get_field("condicion").options.split("\n")
	) - set(CONDICIONES_NO_FACTURABLES)
	cfg.prioridades = {
		"Préstamo": cint(cfg.prioridad_prestamo) or 1,
		"Seguro": cint(cfg.prioridad_seguro) or 2,
		"Cuota": cint(cfg.prioridad_cuota) or 3,
		"Mora": cint(cfg.prioridad_mora) or 4,
	}
	return cfg


def fecha_vencimiento(periodo, cfg):
	inicio, fin = rango_periodo(periodo)
	dia = cint(cfg.dia_vencimiento)
	return fin if not dia or dia > fin.day else date(inicio.year, inicio.month, dia)


def es_facturable(colegiado, cfg=None):
	cfg = cfg or get_config()
	return frappe.db.get_value("Customer", colegiado, "condicion") in cfg.condiciones


def precio(item, fecha, price_list):
	"""Item Price valid on `fecha` (the newest one when several apply)."""
	fecha = getdate(fecha)
	filas = frappe.get_all(
		"Item Price",
		filters={"item_code": item, "price_list": price_list, "selling": 1},
		or_filters=[["customer", "is", "not set"], ["customer", "=", ""]],
		fields=["price_list_rate", "valid_from", "valid_upto"],
		order_by="valid_from desc, creation desc",
	)
	for p in filas:
		if (not p.valid_from or getdate(p.valid_from) <= fecha) and (
			not p.valid_upto or getdate(p.valid_upto) >= fecha
		):
			return flt(p.price_list_rate)
	return 0


# ---------------------------------------------------------------- generation


class Generador:
	def __init__(self, periodo, cfg):
		self.periodo = periodo
		self.inicio, self.fin = rango_periodo(periodo)
		self.cfg = cfg
		self.vence = fecha_vencimiento(periodo, cfg)
		self.claves = set(frappe.get_all("Cargo", filters={"periodo": periodo}, pluck="clave"))
		# what a migrated subscription draft already charges for this period is not generated again
		self.migrados = {
			(c.colegiado, c.item)
			for c in frappe.get_all(
				"Cargo",
				filters={"periodo": periodo, "borrador_migrado": ["is", "set"]},
				fields=["colegiado", "item"],
			)
		}
		self.colegiados = {}
		self.creados = 0
		self.actualizados = 0
		self.omitidos = []

	def datos_colegiado(self, colegiado):
		if colegiado not in self.colegiados:
			self.colegiados[colegiado] = frappe.db.get_value(
				"Customer",
				colegiado,
				["name", "customer_name", "numero_colegiacion", "lugar_trabajo", "condicion"],
				as_dict=1,
			)
		return self.colegiados[colegiado]

	def cuenta(self, colegiado):
		"""The colegiado's Cuenta name, created on the fly for seguros and loans; None if inactive."""
		cuenta = frappe.db.get_value("Cuenta del Colegiado", colegiado, ["name", "activa"], as_dict=1)
		if not cuenta:
			doc = frappe.get_doc({"doctype": "Cuenta del Colegiado", "colegiado": colegiado})
			doc.insert(ignore_permissions=True)
			return doc.name
		return cuenta.name if cuenta.activa else None

	def agregar(self, colegiado, origen, clave, item, cantidad, tarifa, descripcion, **extra):
		if clave in self.claves:
			return
		if (colegiado, item) in self.migrados:
			self.omitidos.append(f"{colegiado} {item}: ya cobrado por un borrador migrado ({descripcion})")
			return
		monto = flt(flt(cantidad) * flt(tarifa), 2)
		if monto <= 0:
			self.omitidos.append(f"{colegiado} {item}: monto 0 ({descripcion})")
			return
		datos = self.datos_colegiado(colegiado)
		frappe.get_doc(
			{
				"doctype": "Cargo",
				"colegiado": colegiado,
				"nombre_colegiado": datos.customer_name,
				"numero_colegiacion": datos.numero_colegiacion,
				"lugar_trabajo": datos.lugar_trabajo,
				"cuenta": extra.pop("cuenta", None) or colegiado,
				"periodo": self.periodo,
				"fecha": self.inicio,
				"fecha_vencimiento": extra.pop("fecha_vencimiento", None) or self.vence,
				"origen": origen,
				"prioridad": self.cfg.prioridades[origen],
				"item": item,
				"descripcion": descripcion,
				"cantidad": cantidad,
				"tarifa": tarifa,
				"monto": monto,
				"clave": clave,
				**extra,
			}
		).insert(ignore_permissions=True)
		self.claves.add(clave)
		self.creados += 1

	def facturable(self, colegiado):
		return self.datos_colegiado(colegiado).condicion in self.cfg.condiciones

	# ---- manual charges

	def cuotas(self, colegiado=None):
		filtros = {"activa": 1}
		if colegiado:
			filtros["colegiado"] = colegiado
		for nombre in frappe.get_all("Cuenta del Colegiado", filters=filtros, pluck="name"):
			cuenta = frappe.get_doc("Cuenta del Colegiado", nombre)
			if not self.facturable(cuenta.colegiado):
				continue
			for row in cuenta.cargos_programados:
				if row.activo and self.aplica(row):
					tarifa = flt(row.tarifa) or precio(row.item, self.inicio, self.cfg.price_list)
					self.agregar(
						cuenta.colegiado,
						"Cuota",
						f"{cuenta.colegiado}|{self.periodo}|CUOTA|{row.name}",
						row.item,
						row.cantidad,
						tarifa,
						f"{row.item_name} — {nombre_periodo(self.periodo)}",
						cuenta=cuenta.name,
						referencia_doctype="Cuenta del Colegiado",
						referencia_name=cuenta.name,
						cargo_programado=row.name,
					)

	def aplica(self, row):
		desde = getdate(row.desde)
		if row.frecuencia == "Única":
			return self.inicio <= desde <= self.fin
		if desde > self.fin or (row.hasta and getdate(row.hasta) < self.inicio):
			return False
		return row.frecuencia == "Mensual" or cint(row.mes) == self.inicio.month

	# ---- seguros

	def seguros(self, colegiado=None):
		af = frappe.qb.DocType("Afiliacion de Seguro")
		query = (
			frappe.qb.from_(af)
			.select(af.name, af.colegiado, af.plan, af.unidades)
			.where(af.fecha_afiliacion <= self.fin)
			.where((af.estado == "Activa") | (af.fecha_baja >= self.inicio))
		)
		if colegiado:
			query = query.where(af.colegiado == colegiado)
		planes = {}
		for a in query.run(as_dict=True):
			if not self.facturable(a.colegiado):
				continue
			cuenta = self.cuenta(a.colegiado)
			if not cuenta:
				continue
			plan = planes.get(a.plan) or planes.setdefault(a.plan, frappe.get_doc("Plan de Seguro", a.plan))
			condicion = plan.condicion_en_fecha(self.inicio) or plan.condiciones[0]
			self.agregar(
				a.colegiado,
				"Seguro",
				f"{a.colegiado}|{self.periodo}|SEG|{a.name}",
				plan.item,
				cint(a.unidades) or 1,
				condicion.cuota_mensual,
				f"{plan.nombre_plan} — {nombre_periodo(self.periodo)}",
				cuenta=cuenta,
				referencia_doctype="Afiliacion de Seguro",
				referencia_name=a.name,
			)

	# ---- FAM loans

	def prestamos(self, colegiado=None):
		item = self.cfg.item_prestamo
		if not item:
			return
		for cuota in cuotas_de_prestamos(self.inicio, self.fin, colegiado):
			if not self.facturable(cuota.applicant):
				continue
			cuenta = self.cuenta(cuota.applicant)
			if not cuenta:
				continue
			clave = f"{cuota.applicant}|{self.periodo}|PREST|{cuota.loan}"
			if clave in self.claves:
				self.refrescar_prestamo(clave, cuota)
				continue
			self.agregar(
				cuota.applicant,
				"Préstamo",
				clave,
				item,
				1,
				cuota.total_payment,
				_("Préstamo FAM {0} — cuota {1}").format(
					cuota.numero or cuota.loan, frappe.format(cuota.payment_date, "Date")
				),
				cuenta=cuenta,
				fecha_vencimiento=cuota.payment_date,
				referencia_doctype="Loan",
				referencia_name=cuota.loan,
				prestamo=cuota.loan,
				fecha_cuota=cuota.payment_date,
			)

	def refrescar_prestamo(self, clave, cuota):
		"""A restructured loan changes its installment; pending loan cargos follow the schedule."""
		cargo = frappe.db.get_value(
			"Cargo", {"clave": clave}, ["name", "estado", "monto", "fecha_cuota"], as_dict=1
		)
		if not cargo or cargo.estado != "Pendiente":
			return
		if flt(cargo.monto) != flt(cuota.total_payment) or getdate(cargo.fecha_cuota) != getdate(cuota.payment_date):
			doc = frappe.get_doc("Cargo", cargo.name)
			doc.update(
				{
					"tarifa": cuota.total_payment,
					"monto": cuota.total_payment,
					"fecha_cuota": cuota.payment_date,
					"fecha_vencimiento": cuota.payment_date,
				}
			)
			doc.flags.ignore_permissions = True
			doc.flags.interno = True
			doc.save()
			self.actualizados += 1


def cuotas_de_prestamos(inicio, fin, colegiado=None):
	"""Installments due between the dates on the active schedule of open FAM loans, one per loan."""
	condicion_colegiado = "and l.applicant = %(colegiado)s" if colegiado else ""
	numero = (
		"l.numero_prestamo" if frappe.get_meta("Loan").has_field("numero_prestamo") else "null"
	)
	filas = frappe.db.sql(
		f"""select l.name loan, l.applicant, {numero} numero,
			min(rs.payment_date) payment_date, sum(rs.total_payment) total_payment
		from `tabLoan Repayment Schedule` lrs
		join `tabRepayment Schedule` rs on rs.parent = lrs.name and rs.parenttype = 'Loan Repayment Schedule'
		join `tabLoan` l on l.name = lrs.loan
		where lrs.docstatus = 1 and lrs.status = 'Active'
			and l.docstatus = 1 and l.applicant_type = 'Customer'
			and l.status not in %(cerrados)s
			and rs.payment_date between %(inicio)s and %(fin)s
			{condicion_colegiado}
		group by l.name""",
		{"inicio": inicio, "fin": fin, "cerrados": PRESTAMOS_CERRADOS, "colegiado": colegiado},
		as_dict=1,
	)
	return filas


@frappe.whitelist()
def generar_cargos(periodo=None, colegiado=None):
	"""Generate the cargos of `periodo` (default: current) that do not exist yet."""
	frappe.only_for(("System Manager", "Accounts Manager", "Accounts User"))
	periodo = periodo or periodo_de()
	validar_periodo(periodo)
	gen = Generador(periodo, get_config())
	gen.cuotas(colegiado)
	gen.seguros(colegiado)
	gen.prestamos(colegiado)
	return {
		"periodo": periodo,
		"creados": gen.creados,
		"actualizados": gen.actualizados,
		"omitidos": gen.omitidos,
	}


# ---------------------------------------------------------------- mora


def generar_mora(fecha=None):
	"""Late fee cargos for overdue cargos of the configured conceptos."""
	cfg = get_config()
	if not cfg.mora_activa or not cfg.item_mora:
		return 0
	conceptos = [c.item for c in cfg.conceptos_mora]
	if not conceptos:
		return 0

	fecha = getdate(fecha or today())
	periodo = periodo_de(fecha)
	limite = add_days(fecha, -cint(cfg.dias_para_mora))
	gen = Generador(periodo, cfg)
	nombre_item = frappe.db.get_value("Item", cfg.item_mora, "item_name")

	vencidos = frappe.get_all(
		"Cargo",
		filters={
			"estado": ["in", ESTADOS_ABIERTOS],
			"origen": ["!=", "Mora"],
			"item": ["in", conceptos],
			"fecha_vencimiento": ["<=", limite],
		},
		fields=["name", "colegiado", "cuenta", "descripcion", "saldo"],
	)
	for c in vencidos:
		if not gen.facturable(c.colegiado):
			continue
		if not frappe.db.get_value("Cuenta del Colegiado", c.cuenta, "activa"):
			continue
		if cfg.frecuencia_mora == "Una vez por cargo":
			clave = f"MORA|{c.name}"
		else:
			clave = f"MORA|{c.name}|{periodo}"
		if frappe.db.exists("Cargo", {"clave": clave}):
			continue
		if cfg.tipo_mora == "Porcentaje del Saldo":
			tarifa = flt(flt(c.saldo) * flt(cfg.valor_mora) / 100, 2)
		else:
			tarifa = flt(cfg.valor_mora)
		gen.agregar(
			c.colegiado,
			"Mora",
			clave,
			cfg.item_mora,
			1,
			tarifa,
			f"{nombre_item} — {c.descripcion}",
			cuenta=c.cuenta,
			referencia_doctype="Cargo",
			referencia_name=c.name,
			cargo_base=c.name,
		)
	return gen.creados


# ---------------------------------------------------------------- voiding


@frappe.whitelist()
def anular_cargos(cargos, motivo):
	"""Void open cargos (and the open mora generated from them)."""
	if isinstance(cargos, str):
		cargos = frappe.parse_json(cargos)
	if not (motivo or "").strip():
		frappe.throw(_("Indique el motivo de la anulación."))
	anulados = 0
	pendientes = list(cargos)
	while pendientes:
		nombre = pendientes.pop()
		doc = frappe.get_doc("Cargo", nombre)
		if doc.estado != "Pendiente":
			if doc.estado == "Anulado":
				continue
			frappe.throw(
				_("El cargo {0} está {1}; solo se anulan cargos pendientes.").format(nombre, _(doc.estado))
			)
		doc.check_permission("write")
		doc.update(
			{"estado": "Anulado", "saldo": 0, "motivo_anulacion": motivo, "fecha_anulacion": today()}
		)
		doc.flags.interno = True
		doc.save()
		anulados += 1
		pendientes += frappe.get_all(
			"Cargo", filters={"cargo_base": nombre, "estado": "Pendiente"}, pluck="name"
		)
	return anulados


@frappe.whitelist()
def estado_de_cargos(colegiado):
	"""Whether the colegiado still generates cargos, and what is open."""
	abiertos = frappe.get_all(
		"Cargo",
		filters={"colegiado": colegiado, "estado": ["in", ESTADOS_ABIERTOS]},
		fields=["name", "estado", "saldo"],
	)
	return {
		"facturable": es_facturable(colegiado),
		"condicion": frappe.db.get_value("Customer", colegiado, "condicion"),
		"pendientes": [c.name for c in abiertos if c.estado == "Pendiente"],
		"parciales": len([c for c in abiertos if c.estado == "Parcial"]),
		"monto": sum(flt(c.saldo) for c in abiertos if c.estado == "Pendiente"),
	}


@frappe.whitelist()
def anular_pendientes_del_colegiado(colegiado, motivo):
	return anular_cargos(estado_de_cargos(colegiado)["pendientes"], motivo)


# ---------------------------------------------------------------- scheduler


def anular_cargos_de_prestamos_cerrados():
	"""A loan paid off early in Lending leaves its pending installment cargos without object."""
	cargos = frappe.db.sql(
		"""select c.name, c.prestamo from tabCargo c join tabLoan l on l.name = c.prestamo
		where c.origen = 'Préstamo' and c.estado = 'Pendiente' and (l.status in %s or l.docstatus = 2)""",
		(PRESTAMOS_CERRADOS,),
		as_dict=1,
	)
	for c in cargos:
		anular_cargos([c.name], _("El préstamo {0} fue cerrado o cancelado en Lending.").format(c.prestamo))
	return len(cargos)


def tarea_diaria():
	cfg = get_config()
	anular_cargos_de_prestamos_cerrados()
	if not cfg.generacion_activa:
		return
	hoy = getdate(today())
	if hoy.day >= (cint(cfg.dia_generacion) or 1):
		generar_cargos(periodo_de(hoy))
	generar_mora(hoy)
