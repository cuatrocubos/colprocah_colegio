from colprocah_colegio.seguros.doctype.plan_de_seguro.plan_de_seguro import actualizar_condiciones_vigentes
from colprocah_colegio.seguros.doctype.poliza_de_seguro.poliza_de_seguro import actualizar_estados


def daily():
	actualizar_estados()
	actualizar_condiciones_vigentes()
