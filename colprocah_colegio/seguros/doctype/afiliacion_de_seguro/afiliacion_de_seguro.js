// Copyright (c) 2026, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

frappe.ui.form.on("Afiliacion de Seguro", {
	setup(frm) {
		frm.set_query("plan", () => ({ filters: { activo: 1 } }));
	},

	refresh(frm) {
		if (frm.is_new()) return;

		frm.add_custom_button(__("Reclamo"), () => {
			frappe.new_doc("Reclamo de Seguro", { afiliacion: frm.doc.name });
		}, __("Crear"));

		if (frm.doc.estado === "Activa") {
			frm.add_custom_button(__("Cambiar de Plan"), () => cambiar_plan(frm), __("Crear"));
			frm.add_custom_button(__("Dar de Baja"), () => dar_de_baja(frm));
		}
	},
});

frappe.ui.form.on("Beneficiario Seguro", {
	porcentaje: total_porcentaje,
	beneficiarios_remove: total_porcentaje,
});

function total_porcentaje(frm) {
	const total = (frm.doc.beneficiarios || []).reduce((s, b) => s + flt(b.porcentaje), 0);
	frm.set_value("total_porcentaje", total);
}

function dar_de_baja(frm) {
	frappe.prompt(
		[
			{
				fieldname: "fecha_baja",
				fieldtype: "Date",
				label: __("Fecha de Baja"),
				reqd: 1,
				default: frappe.datetime.get_today(),
			},
			{
				fieldname: "motivo_baja",
				fieldtype: "Select",
				label: __("Motivo"),
				reqd: 1,
				options: ["Renuncia", "Fallecimiento", "Mora", "Otro"],
			},
			{ fieldname: "observaciones", fieldtype: "Small Text", label: __("Observaciones") },
		],
		(values) => {
			frm.set_value({ estado: "Dada de Baja", ...values });
			frm.save();
		},
		__("Dar de Baja"),
		__("Dar de Baja"),
	);
}

function cambiar_plan(frm) {
	frappe.prompt(
		[
			{
				fieldname: "nuevo_plan",
				fieldtype: "Link",
				label: __("Nuevo Plan"),
				options: "Plan de Seguro",
				reqd: 1,
				get_query: () => ({ filters: { activo: 1, name: ["!=", frm.doc.plan] } }),
			},
			{
				fieldname: "fecha",
				fieldtype: "Date",
				label: __("Fecha del Cambio"),
				reqd: 1,
				default: frappe.datetime.get_today(),
				description: __("La afiliación actual se da de baja el día anterior."),
			},
		],
		(values) => {
			frappe
				.call({
					method: "colprocah_colegio.seguros.doctype.afiliacion_de_seguro.afiliacion_de_seguro.cambiar_plan",
					args: { afiliacion: frm.doc.name, ...values },
					freeze: true,
				})
				.then(({ message }) => frappe.set_route("Form", "Afiliacion de Seguro", message));
		},
		__("Cambiar de Plan"),
		__("Cambiar"),
	);
}
