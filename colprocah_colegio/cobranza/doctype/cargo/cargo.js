// Copyright (c) 2026, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

frappe.ui.form.on("Cargo", {
	refresh(frm) {
		if (frm.doc.estado === "Pendiente") {
			frm.add_custom_button(__("Anular"), () => {
				frappe.prompt(
					{ fieldname: "motivo", fieldtype: "Small Text", label: __("Motivo"), reqd: 1 },
					({ motivo }) =>
						frappe
							.call("colprocah_colegio.cobranza.generador.anular_cargos", {
								cargos: [frm.doc.name],
								motivo,
							})
							.then(() => frm.reload_doc()),
					__("Anular Cargo"),
					__("Anular"),
				);
			});
		}
	},
});
