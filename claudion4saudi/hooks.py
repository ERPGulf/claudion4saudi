app_name = "claudion4saudi"
app_title = "Claudion4Saudi"
app_publisher = "Claudion"
app_description = "ZATCA advance payment invoices (Advance Sales Invoice) and partial invoices for ERPNext"
app_email = "support@ERPGulf.com"
app_license = "mit"

from . import __version__ as app_version

# The ZATCA submission itself lives in zatca_erpgulf, which looks for this app by its
# name ("claudion4saudi") before it handles advance payments. Do not rename the app.

doctype_js = {
    "Sales Order": [
        "public/js/custom_sales_order.js",  # Create > Partial Invoice
        "public/js/adv_sales_invoice.js",  # Create > Advance Sales Invoice
    ],
    "Sales Invoice": [
        "public/js/custom_sales_invoice.js",  # locks the items of a partial invoice
        "public/js/new_fetch.js",  # Fetch Advance Sales Invoice button
    ],
    "Advance Sales Invoice": [
        "public/js/zatca_button.js",
        "public/js/badge.js",
    ],
}

# Lets a Sales Invoice use an Advance Sales Invoice under "Get Advances Received" and set
# it off on submit. Only one app on a site can replace the Sales Invoice class.
override_doctype_class = {
    "Sales Invoice": "claudion4saudi.advance_in_sales_invoice.CustomSalesInvoice",
}

doc_events = {
    "Advance Sales Invoice": {
        "before_cancel": "zatca_erpgulf.zatca_erpgulf.validations.before_save",
        "on_submit": "zatca_erpgulf.zatca_erpgulf.advance_payment.zatca_background_on_submit",
    },
}

fixtures = [
    {"dt": "Custom Field", "filters": {"module": "Claudion4Saudi"}},
]
