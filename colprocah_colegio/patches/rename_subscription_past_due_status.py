import frappe


def execute():
	"""ERPNext v16 renamed the Subscription status "Past Due Date" to "Grace Period" without
	migrating existing records, so those subscriptions fail validation on any save (including
	when an Afiliación de Seguro adds or removes its plan)."""
	frappe.db.sql("update tabSubscription set status = 'Grace Period' where status = 'Past Due Date'")
