import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate, today

ESTADOS_SUSCRIPCION_CERRADA = ("Cancelled", "Completed")


def validar_periodos(rows, desde, hasta, etiqueta):
	"""Sort the rows by start date and check that periods are valid and do not overlap."""
	rows.sort(key=lambda r: getdate(r.get(desde)))
	for idx, row in enumerate(rows, start=1):
		row.idx = idx
		if getdate(row.get(hasta)) < getdate(row.get(desde)):
			frappe.throw(
				_("{0}, fila {1}: la fecha final es anterior a la fecha inicial.").format(etiqueta, idx)
			)
		if idx > 1 and getdate(row.get(desde)) <= getdate(rows[idx - 2].get(hasta)):
			frappe.throw(
				_("{0}, fila {1}: el período se traslapa con el de la fila {2}.").format(
					etiqueta, idx, idx - 1
				)
			)


def periodo_en_fecha(rows, desde, hasta, fecha=None):
	"""Row whose period covers `fecha`; else the latest one already started; else None.

	A plan keeps its last conditions until a new vigencia is registered, so an expired
	row still applies after its end date."""
	fecha = getdate(fecha or today())
	iniciados = [r for r in rows if getdate(r.get(desde)) <= fecha]
	if not iniciados:
		return None
	iniciados.sort(key=lambda r: getdate(r.get(desde)))
	return iniciados[-1]


def edad_en_fecha(fecha_nacimiento, fecha=None):
	if not fecha_nacimiento:
		return None
	nacimiento = getdate(fecha_nacimiento)
	fecha = getdate(fecha or today())
	return fecha.year - nacimiento.year - ((fecha.month, fecha.day) < (nacimiento.month, nacimiento.day))


def dia_anterior(fecha, minimo=None):
	"""Day before `fecha`, but never before `minimo`."""
	anterior = add_days(getdate(fecha), -1)
	if minimo and date_diff(anterior, getdate(minimo)) < 0:
		return getdate(minimo)
	return anterior
