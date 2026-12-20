# Privacy policy draft

**Draft for review.** This document describes the ASYSIA Advanced Inventory Analysis application. It is not legal advice and does not replace the privacy notice of the organization hosting ERPNext. The publisher must review and approve it, add an effective date and publish it at a verified public URL before Marketplace submission.

## Data handled by the application

The application reads inventory and purchasing information already stored in the user's ERPNext site. Depending on user permissions and selected filters, this can include company, warehouse, item, stock ledger, balance, reservation, purchase receipt, supplier, purchase price and planning information. The application calculates inventory analytics and recommendations from this data.

The application does not send ERPNext inventory information to ASYSIA or a third-party analytics service as part of its documented dashboard behavior. It does not create purchase orders, stock entries or reservations. Authorized CSV export saves selected results through the user's browser. Site operators remain responsible for their own logging, backups, hosting telemetry and retention.

## Access and security

Server-side Frappe permissions determine the company, warehouse, item, document and price information available to a user. The application is intended for authenticated ERPNext users. Guest access to inventory analytics and exports is denied. Site administrators control settings and the surrounding ERPNext user and role configuration.

No software can guarantee security in every customized deployment. Keep Frappe, ERPNext and the application updated, restrict account access, protect backups and review site logs and exports under the organization's policies.

## Retention and deletion

The application does not maintain a separate analytics database or shared cross-user result cache. Source data, exports, backups and logs remain subject to the ERPNext site's and hosting operator's retention and deletion policies. Contact the site administrator for requests concerning records held by a particular ERPNext site.

## Third parties and contact

The application has no external runtime analytics dependency. ERPNext and infrastructure providers may process information under their own terms and privacy notices. Application support contact: contact@asysiallc.com. The owner has verified forwarding and delivery. Do not send passwords, session cookies, API keys, backups or identifiable inventory exports to support.

## Changes and questions

The publisher should provide a verified public policy URL, effective date, privacy contact and process for policy changes before release. Until then this draft is not an operative public privacy commitment.
