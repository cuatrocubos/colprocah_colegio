// Copyright (c) 2026, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

const periodo_actual = () => frappe.datetime.get_today().slice(0, 7);

frappe.query_reports["Cargos por Periodo"] = {
	filters: [
		{
			fieldname: "desde",
			label: __("Desde (AAAA-MM)"),
			fieldtype: "Data",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -5).slice(0, 7),
			reqd: 1,
		},
		{ fieldname: "hasta", label: __("Hasta (AAAA-MM)"), fieldtype: "Data", default: periodo_actual(), reqd: 1 },
		{
			fieldname: "mostrar",
			label: __("Mostrar"),
			fieldtype: "Select",
			options: ["Saldo Pendiente", "Total Generado"],
			default: "Saldo Pendiente",
		},
		{
			fieldname: "vista",
			label: __("Vista"),
			fieldtype: "Select",
			options: ["Resumen por Colegiado", "Detalle"],
			default: "Resumen por Colegiado",
		},
		{ fieldname: "colegiado", label: __("Colegiado"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "lugar_trabajo", label: __("Lugar de Trabajo"), fieldtype: "Link", options: "Customer" },
		{
			fieldname: "origen",
			label: __("Origen"),
			fieldtype: "Select",
			options: ["", "Cuota", "Seguro", "Préstamo", "Mora"],
		},
		{ fieldname: "item", label: __("Concepto"), fieldtype: "Link", options: "Item" },
	],
};
