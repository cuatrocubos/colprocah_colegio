frappe.listview_settings["Cobro"] = {
	add_fields: ["docstatus", "diferencia"],
	get_indicator(doc) {
		if (doc.docstatus === 1) return [__("Aplicado"), "green", "docstatus,=,1"];
		if (doc.docstatus === 2) return [__("Cancelado"), "red", "docstatus,=,2"];
		return [__("Borrador"), "orange", "docstatus,=,0"];
	},
};
