## Claudion4Saudi

ZATCA advance payment invoices for ERPNext in Saudi Arabia.

From version 2 this app does one job. Desk themes moved to
[erpgulf_themes](https://github.com/ERPGulf/erpgulf_themes); general add-ons for Claudion
clients live in [claudion-addons](https://github.com/ERPGulf/claudion-addons).

### What it adds

- **Advance Sales Invoice**: a document for an advance received against a Sales Order.
  It is submitted to ZATCA when it is submitted in ERPNext, and can be re-sent from
  the **Zatca Phase-2 > Send invoice to Zatca** button.
- **Sales Order > Create > Advance Sales Invoice**: starts one from the order.
- **Sales Invoice > Fetch Advance Sales Invoice**: lists the order's advances on the final
  invoice, so ZATCA receives them as prepaid amounts.
- **Sales Order > Create > Partial Invoice**: makes a Sales Invoice for one payment term of
  the order's payment schedule.

### Requires

[zatca_erpgulf](https://github.com/ERPGulf/zatca_erpgulf) must be installed on the same site.
It does the ZATCA submission, and it looks for this app by the name `claudion4saudi`, so the
app must keep that name.

### Upgrading from version 1

Run `bench migrate`. A one-time patch removes what the app no longer provides (rate-detail
sections on Quotation and Purchase Invoice, two empty reports, the old themes). Fields that
may hold your own data (supplier CR number, Arabic names, RFQ reference and so on) are left
on the site as they are. Advance Sales Invoice records are not touched.

#### License

mit
