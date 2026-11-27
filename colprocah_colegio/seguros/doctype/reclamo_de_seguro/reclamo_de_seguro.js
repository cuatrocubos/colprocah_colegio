// Copyright (c) 2026, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

const RECLAMO = "colprocah_colegio.seguros.doctype.reclamo_de_seguro.reclamo_de_seguro";

frappe.ui.form.on("Reclamo de Seguro", {
	setup(frm) {
		frm.set_query("asiento_contable", "pagos", () => ({ filters: { docstatus: 1 } }));
	},

	refresh(frm) {
		if (frm.is_new()) return;

		if (["Aprobado", "Pagado"].includes(frm.doc.estado) && !frm.doc.pagos.length) {
			frm.add_custom_button(__("Cargar Beneficiarios"), () => cargar_beneficiarios(frm));
		}

		if (frm.doc.tipo_siniestro === "Fallecimiento") {
			frm.add_custom_button(__("Dar de Baja Afiliaciones del Colegiado"), () => {
				frappe.confirm(
					__(
						"Se darán de baja todas las afiliaciones activas de {0} y se quitarán sus seguros de la suscripción. ¿Continuar?",
						[frm.doc.nombre_colegiado],
					),
					() =>
						frappe
							.call({ method: `${RECLAMO}.dar_de_baja_por_fallecimiento`, args: { reclamo: frm.doc.name } })
							.then(({ message }) =>
								frappe.show_alert({
									message: __("{0} afiliación(es) dadas de baja", [message.length]),
									indicator: "green",
								}),
							),
				);
			});
		}
	},
});

frappe.ui.form.on("Pago Reclamo Seguro", {
	monto: set_totales,
	fecha_pago: set_totales,
	pagos_remove: set_totales,
});

function set_totales(frm) {
	const pagado = (frm.doc.pagos || []).filter((p) => p.fecha_pago).reduce((s, p) => s + flt(p.monto), 0);
	frm.set_value("total_pagado", pagado);
	frm.set_value("saldo_pendiente", flt(frm.doc.monto_aprobado) - pagado);
}

function cargar_beneficiarios(frm) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Guarde el reclamo antes de cargar los beneficiarios."));
		return;
	}
	frappe.call({ method: `${RECLAMO}.get_beneficiarios`, args: { reclamo: frm.doc.name } }).then(({ message }) => {
		frm.clear_table("pagos");
		(message || []).forEach((row) => frm.add_child("pagos", row));
		frm.refresh_field("pagos");
		set_totales(frm);
		frm.dirty();
	});
}
