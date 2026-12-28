"""One-time clean-up for sites that had claudion4saudi before version 2.

From version 2 this app holds only the ZATCA advance payment feature (Advance Sales Invoice)
and the partial invoice made from a Sales Order. Everything else was taken out of the app:
desk themes, the rate-detail tables on Quotation and Purchase Invoice, two empty reports,
Item Location and a number of extra fields.

What this does on a site that already has the old version:

* removes what can no longer work without the app's code (the rate-detail sections, the
  reports). Theme settings and each user's theme are left as they are;
* leaves every field that may hold a client's own data exactly where it is. Those fields
  simply stop belonging to this app, so a later fixture export will not bring them back
  into it;
* never touches Advance Sales Invoice, its fields or its records.

A new site never runs this: it has nothing to clean.
"""

import frappe

MODULE = "Claudion4Saudi"

# Fields that stay with this app. They match fixtures/custom_field.json.
KEPT_FIELD_DOCTYPE = "Advance Sales Invoice"
KEPT_FIELDS = (
	"Sales Invoice-custom_fetch_advance_sales_invoice",
	"Sales Invoice-custom_advances_copy",
	"Sales Invoice-custom_sales_order_payment_term",
	"Payment Entry Reference-custom_item_tax_template",
)

# The rate-detail sections. Their tables were filled by code that is gone.
REMOVED_FIELDS = (
	"Quotation-custom_last_recent_transactions",
	"Quotation-custom_quote_sales_price",
	"Quotation-custom_column_break_fedgt",
	"Quotation-custom_purchase_item_details",
	"Quotation-custom_column_break_bidyk",
	"Quotation-custom_quotation_itemwise_rate_details",
	"Purchase Invoice-custom_transaction_details",
	"Purchase Invoice-custom_section_break_w0sc2",
	"Purchase Invoice-custom_purchase_invoice_itemwise_rate_details",
)

REMOVED_CHILD_DOCTYPES = (
	"Quote Sales Price",
	"Purchase Item Details",
	"Quotation Itemwise Rate Details",
	"Purchase Invoice Itemwise Rate Details",
)

# Both were empty: they returned no columns and no rows.
REMOVED_REPORTS = ("test report1", "Accounts Receivable Summary - Claudion")

FRAPPE_THEMES = ("Light", "Dark", "Automatic")


def execute():
	remove_rate_detail_sections()
	remove_reports()
	keep_or_remove_item_location()
	# Theme settings are left as they are. erpgulf_themes takes them over when installed.
	release_other_customisations()
	frappe.clear_cache()


def remove_rate_detail_sections():
	for name in REMOVED_FIELDS:
		frappe.delete_doc("Custom Field", name, force=True, ignore_missing=True)
	for name in REMOVED_CHILD_DOCTYPES:
		# Removes the DocType entry only. Frappe does not drop the table.
		frappe.delete_doc("DocType", name, force=True, ignore_missing=True)


def remove_reports():
	for name in REMOVED_REPORTS:
		frappe.delete_doc("Report", name, force=True, ignore_missing=True, ignore_on_trash=True)


def keep_or_remove_item_location():
	"""Item Location is a list a client may have filled in, so it is not deleted if it has rows.

	With records, it stays on the site as a custom DocType (it had no code of its own, so it
	works the same). Without records, it is removed.
	"""
	doctype = "Item Location"
	if not frappe.db.exists("DocType", doctype):
		return
	if frappe.db.table_exists(doctype) and frappe.db.count(doctype):
		frappe.db.set_value("DocType", doctype, "custom", 1)
	else:
		frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)


def hand_themes_back_not_used():
	"""The old themes' stylesheets are gone. Themes now come from the erpgulf_themes app."""
	if "erpgulf_themes" in frappe.get_installed_apps():
		return  # that app looks after the theme list and each user's theme

	ours = False
	for prop in ("options", "default"):
		name = f"User-desk_theme-{prop}"
		if frappe.db.get_value("Property Setter", name, "module") == MODULE:
			frappe.delete_doc("Property Setter", name, force=True, ignore_missing=True)
			ours = True
	if not ours:
		return

	# Anyone still on one of the old themes goes to Frappe's Light.
	User = frappe.qb.DocType("User")
	(
		frappe.qb.update(User)
		.set(User.desk_theme, "Light")
		.where(User.desk_theme.isnull() | User.desk_theme.notin(FRAPPE_THEMES))
	).run()


def release_other_customisations():
	"""Fields and property setters that stay on the site but are no longer part of this app."""
	for name in frappe.get_all(
		"Custom Field",
		filters={"module": MODULE, "dt": ("!=", KEPT_FIELD_DOCTYPE), "name": ("not in", KEPT_FIELDS)},
		pluck="name",
	):
		frappe.db.set_value("Custom Field", name, "module", None, update_modified=False)

	for name in frappe.get_all("Property Setter", filters={"module": MODULE, "name": ("not like", "User-desk_theme-%")}, pluck="name"):
		frappe.db.set_value("Property Setter", name, "module", None, update_modified=False)
