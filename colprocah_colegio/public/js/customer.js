// When a colegiado moves to a condición that no longer generates cargos (Inactivo, Fallecido,
// ...), ask whether their pending cargos should be voided.
frappe.ui.form.on("Customer", {
	refresh(frm) {
		frm._condicion_guardada = frm.doc.condicion;
	},

	after_save(frm) {
		const antes = frm._condicion_guardada;
		frm._condicion_guardada = frm.doc.condicion;
		if (!frm.doc.condicion || antes === frm.doc.condicion) return;

		frappe
			.call("colprocah_colegio.cobranza.generador.estado_de_cargos", { colegiado: frm.doc.name })
			.then(({ message: e }) => {
				if (e.facturable || !e.pendientes.length) return;
				const d = new frappe.ui.Dialog({
					title: __("Colegiado {0}", [__(e.condicion)]),
					fields: [
						{
							fieldtype: "HTML",
							options: `<p>${__(
								"{0} ya no genera cargos nuevos. Tiene {1} cargos pendientes por {2}. ¿Desea anularlos?",
								[frappe.utils.escape_html(frm.doc.customer_name), e.pendientes.length, format_currency(e.monto)],
							)}</p>${e.parciales ? `<p class="text-muted">${__("{0} cargos parcialmente facturados no se anulan.", [e.parciales])}</p>` : ""}`,
						},
						{
							fieldname: "motivo",
							fieldtype: "Small Text",
							label: __("Motivo"),
							reqd: 1,
							default: __("Colegiado {0}", [__(e.condicion)]),
						},
					],
					primary_action_label: __("Anular Pendientes"),
					primary_action({ motivo }) {
						d.hide();
						frappe
							.call("colprocah_colegio.cobranza.generador.anular_pendientes_del_colegiado", {
								colegiado: frm.doc.name,
								motivo,
							})
							.then(({ message }) =>
								frappe.show_alert({ message: __("{0} cargos anulados", [message]), indicator: "green" }),
							);
					},
					secondary_action_label: __("Conservar Pendientes"),
				});
				d.show();
			});
	},
});
