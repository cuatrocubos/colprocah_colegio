frappe.listview_settings["Cargo"] = {
	add_fields: ["estado", "saldo"],
	get_indicator(doc) {
		const colores = { Pendiente: "orange", Parcial: "yellow", Facturado: "green", Anulado: "gray" };
		return [__(doc.estado), colores[doc.estado] || "gray", `estado,=,${doc.estado}`];
	},
	onload(listview) {
		listview.page.add_inner_button(__("Generar Cargos del Período"), () => {
			frappe.prompt(
				{
					fieldname: "periodo",
					fieldtype: "Data",
					label: __("Período (AAAA-MM)"),
					reqd: 1,
					default: frappe.datetime.get_today().slice(0, 7),
				},
				({ periodo }) =>
					frappe
						.call({
							method: "colprocah_colegio.cobranza.generador.generar_cargos",
							args: { periodo },
							freeze: true,
							freeze_message: __("Generando cargos..."),
						})
						.then(({ message: r }) => {
							frappe.msgprint(
								__("{0}: {1} cargos creados, {2} actualizados.", [r.periodo, r.creados, r.actualizados]),
							);
							listview.refresh();
						}),
				__("Generar Cargos"),
				__("Generar"),
			);
		});
	},
};
