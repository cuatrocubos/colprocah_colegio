// Copyright (c) 2024, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

frappe.ui.form.on("Poliza de Seguro", {
	refresh(frm) {
		if (frm.is_new()) return;

		frm.add_custom_button(__("Listado de Asegurados"), () => {
			frappe.set_route("query-report", "Listado de Asegurados", { poliza: frm.doc.name });
		});

		if (frm.doc.estado !== "Cancelada") {
			frm.add_custom_button(__("Renovar Póliza"), () => renovar(frm)).addClass("btn-primary");
		}
	},
});

function renovar(frm) {
	frm.call("get_siguiente_vigencia").then(({ message: sig }) => {
		const d = new frappe.ui.Dialog({
			title: __("Renovar Póliza {0}", [frm.doc.numero_poliza]),
			fields: [
				{
					fieldname: "fecha_inicio",
					fieldtype: "Date",
					label: __("Inicio de la Nueva Vigencia"),
					reqd: 1,
					default: sig.fecha_inicio,
				},
				{
					fieldname: "fecha_vencimiento",
					fieldtype: "Date",
					label: __("Vencimiento"),
					reqd: 1,
					default: sig.fecha_vencimiento,
				},
				{
					fieldname: "prima_anual",
					fieldtype: "Currency",
					label: __("Prima Anual"),
					default: sig.prima_anual,
				},
				{
					fieldname: "copiar_condiciones",
					fieldtype: "Check",
					label: __("Copiar las condiciones actuales a cada plan activo"),
					default: 1,
					description: __(
						"Agrega a cada plan una fila con la nueva vigencia y la misma suma asegurada y cuota. Si las condiciones cambiaron, edite después cada plan.",
					),
				},
			],
			primary_action_label: __("Renovar"),
			primary_action(values) {
				d.hide();
				frm.call("renovar", values).then(({ message: planes }) => {
					frm.reload_doc();
					if (planes && planes.length) {
						const links = planes
							.map((p) => `<li>${frappe.utils.get_form_link("Plan de Seguro", p, true)}</li>`)
							.join("");
						frappe.msgprint({
							title: __("Póliza renovada"),
							indicator: "green",
							message: __("Se copiaron las condiciones a estos planes:") + `<ul>${links}</ul>`,
						});
					} else {
						frappe.show_alert({ message: __("Póliza renovada"), indicator: "green" });
					}
				});
			},
		});
		d.show();
	});
}
