// Copyright (c) 2026, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

frappe.query_reports["Listado de Asegurados"] = {
	filters: [
		{
			fieldname: "fecha",
			label: __("Asegurados al"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{ fieldname: "aseguradora", label: __("Aseguradora"), fieldtype: "Link", options: "Aseguradora" },
		{
			fieldname: "poliza",
			label: __("Póliza"),
			fieldtype: "Link",
			options: "Poliza de Seguro",
			get_query: () => {
				const aseguradora = frappe.query_report.get_filter_value("aseguradora");
				return aseguradora ? { filters: { aseguradora } } : {};
			},
		},
		{
			fieldname: "plan",
			label: __("Plan"),
			fieldtype: "Link",
			options: "Plan de Seguro",
			get_query: () => {
				const poliza = frappe.query_report.get_filter_value("poliza");
				return poliza ? { filters: { poliza } } : {};
			},
		},
		{
			fieldname: "tipo_seguro",
			label: __("Tipo de Seguro"),
			fieldtype: "Select",
			options: ["", "Vida Colectivo", "Gastos Medicos"],
		},
		{ fieldname: "colegiado", label: __("Colegiado"), fieldtype: "Link", options: "Customer" },
	],
};
