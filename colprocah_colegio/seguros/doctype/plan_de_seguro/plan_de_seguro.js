// Copyright (c) 2024, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

frappe.ui.form.on("Plan de Seguro", {
	setup(frm) {
		frm.set_query("item", () => ({ filters: { item_group: "Seguros", disabled: 0 } }));
		frm.set_query("poliza", () => ({ filters: { estado: ["!=", "Cancelada"] } }));
	},

	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Listado de Asegurados"), () => {
			frappe.set_route("query-report", "Listado de Asegurados", { plan: frm.doc.name });
		});
		frm.add_custom_button(__("Nueva Afiliación"), () => {
			frappe.new_doc("Afiliacion de Seguro", { plan: frm.doc.name });
		});
	},

	poliza(frm) {
		if (!frm.doc.poliza || (frm.doc.condiciones || []).length) return;
		frappe.db
			.get_value("Poliza de Seguro", frm.doc.poliza, ["vigencia_desde", "vigencia_hasta"])
			.then(({ message: v }) => {
				if (!v || !v.vigencia_desde) return;
				frm.add_child("condiciones", {
					fecha_desde: v.vigencia_desde,
					fecha_hasta: v.vigencia_hasta,
				});
				frm.refresh_field("condiciones");
			});
	},
});
