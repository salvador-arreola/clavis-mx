# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Small businesses and freelancers in Mexico who invoice their services and get paid by bank transfer. Today they chase
payments by message, check their bank statement to see who paid, match each transfer to an invoice by hand, and then
issue the payment complement (REP) the SAT requires. They use Clavis from a laptop at the office and from their phone
between jobs.

Their customers, who receive the invoice and pay it, are a second audience. They see the invoice email, the payment
page and the CoDi request in their banking app, and have no account in Clavis.

During Hackatón México 2026 (delivery on 2026-12-12), the hackathon jury evaluates the product through a demo account
(jurado@clavis.mx). Their charges use real money, capped at $1.00 per invoice.

## Product Purpose

Clavis attaches a CoDi charge to every electronic invoice (CFDI 4.0). When the customer pays, by QR or by a request in
their banking app, the payment is reconciled on its own. Clavis matches it to the invoice, issues the payment
complement, emails the receipt and updates the dashboard. Success means a business invoices and collects without
reading its bank statement or typing references, and knows at a glance what is paid, pending and overdue.

## Positioning

Invoicing and collecting are one act. Each invoice carries its own charge, so a payment can't arrive without knowing
which invoice it settles. Built on that:

- **Invoice and charge in one:** stamping, charging, reconciliation and the payment complement happen without manual
  steps.
- **Collection that runs itself:** due dates, overdue state, and automatic reminders by email and CoDi request to the
  customer's phone.
- **No card or terminal commissions:** CoDi transfers go straight from the customer's bank to the business's account,
  and pey charges nothing today. The payer's bank may still charge a fee, and Clavis records only the base amount.

## Operating Context

- **Fiscal documents:** CFDI 4.0 invoices (PPD, payment form 99), payment complements (REP) per payment, and
  cancellations with acknowledgment, stamped through Facturapi. Today this runs in Facturapi's test mode: UUID, XML and
  PDF, but no fiscal validity.
- **Payments:** CoDi through the pey API, as a QR that lasts up to 24 hours or a 15-minute push request. A shared
  payment page renews an expired QR. Webhooks and a polling fallback reconcile payments.
- **Refunds:** pey cannot send money back. Late payments on canceled invoices and overpayments are set aside as "por
  devolver", with the payer's CLABE. The business sends the SPEI transfer from its bank and registers the tracking key.
- **Email:** Resend from the business domain (facturas@clavis.mx) for invoice, receipt, cancellation and reminder
  emails.
- **Roles:** owner (real business, real money), demo (the jury's account, real money with caps, emails only to itself)
  and sandbox (any new account, simulated payments).

## Capabilities and Constraints

- **Stack:** FastAPI on Cloud Run, Vue 3 with Vite and TypeScript on Firebase Hosting, Firestore and Firebase Auth.
  Two sites: the landing at clavis.mx (with the privacy notice at /privacidad) and the app at app.clavis.mx.
- **Single business today:** all charges settle to one CLABE, under one Facturapi test organization. Opening Clavis to
  many businesses needs a Facturapi organization and a pey bank account per business, plus a platform agreement with
  pey. This is undecided and planned beyond the hackathon.
- **Terms:** CFDI, REP (complemento de pago), CoDi, CLABE, clave de rastreo, "por devolver", vencida, folio and UUID
  (folio fiscal).
- **Undecided:** the production PAC (Facturapi or an alternative), pricing for businesses and the legal entity.

## Brand Commitments

- **Name and logo:** the name is Clavis, Latin for "key". The logo is the "Cerradura C" symbol, a C that is also a
  keyhole seen from the side. It uses navy `#1e3a5f`, with the wordmark in IBM Plex Sans SemiBold. Masters and usage
  rules are in `assets/brand/` (`assets/brand/README.md`).
- **Voice:** Mexican Spanish, addressing the user as "tú". Plain and direct, with no fiscal jargon the user doesn't
  need.
- **Demo honesty:** always say that invoices are stamped in test mode and that the demo account's charges use real
  money. Never invent customers, testimonials, figures or claims.

## Evidence on Hand

- **Real-money tests in production:** QR payment, payment complement, and invoice, receipt and cancellation emails. A
  push request reached a phone but was not paid.
- **Demo data:** the demo business holds six fictional invoices ($0.30–$1.00; overdue, pending and one canceled).
  These are labeled as demo data, not customers.
- **Not on hand:** customers, testimonials, usage metrics or press. Future work must not fabricate any of them.

## Product Principles

1. **The invoice is the charge.** Every flow starts from an invoice and ends with it settled, never with a loose
   payment.
2. **Nothing to reconcile by hand.** If the user has to compare a statement against invoices, the product failed.
3. **Money states are explicit.** Paid, partial, overpaid, overdue, canceled and "por devolver" are always visible and
   never ambiguous.
4. **Tell the truth about money and fiscal status.** Test mode, simulated payments, caps and fees are stated where they
   apply.
5. **The customer needs nothing new.** Paying works from any banking app with CoDi, with no account or download.
