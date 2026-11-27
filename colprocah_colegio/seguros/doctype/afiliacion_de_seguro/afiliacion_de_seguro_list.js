frappe.listview_settings["Afiliacion de Seguro"] = {
	add_fields: ["estado"],
	get_indicator(doc) {
		return doc.estado === "Activa"
			? [__("Activa"), "green", "estado,=,Activa"]
			: [__("Dada de Baja"), "gray", "estado,=,Dada de Baja"];
	},
};
