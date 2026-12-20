# Privacy Policy

**ASYSIA Advanced Inventory Analysis v1.0.0**

**Effective date: December 20, 2026**

ASYSIA Advanced Inventory Analysis is an independent open-source project published by Dinesh Kumar Garg, its developer and copyright owner. This policy explains how the application handles information when installed on a Frappe and ERPNext site. It applies to the application's processing; the organization operating the site remains responsible for its own privacy notices and practices.

## Information the application processes

The application reads information held by the ERPNext site to calculate historical inventory analysis and current, read-only planning recommendations. Depending on the user's permissions and selected filters, this can include company and currency, warehouse, item and unit of measure, stock balances and ledger movements, reservations, purchase orders, purchase receipts or qualifying purchase invoices, and related valuation or planning fields. The application uses the signed-in user's authorized scope and permission checks to determine which information can contribute to results.

Dashboard results are returned to the user's browser for display. The application also supports CSV downloads when the user has the required export permission. An export is rechecked by the server and delivered to the browser; the user or site operator controls where downloaded files are stored and how they are shared.

## Where processing occurs and disclosures

Application calculations run within the Frappe/ERPNext site where the application is installed. The application source has no external analytics or telemetry integration and does not send inventory information to ASYSIA or another analytics service. The application does not maintain a separate analytics database or shared cross-user result cache. Dashboard responses are marked private and non-cacheable; the browser retains current results in page memory for display until they are replaced or the page is left.

The application does not itself create purchase orders, stock entries, stock reservations, or other inventory transactions. The Frappe/ERPNext site, its hosting provider, enabled integrations, browser, network and operator may process information under their own configurations and terms. Their handling is outside this application's control and should be covered by the operator's notices and agreements.

## Access and security

Access depends on authenticated ERPNext accounts, roles, document and field permissions, company and warehouse access, and site configuration. Guest access to dashboard inventory data and exports is denied by the application endpoint. Site administrators manage user access and application settings. A site with custom permissions or integrations should be reviewed by its operator.

The application applies server-side permission checks to dashboard calculations and rechecks authorization for CSV export. These controls do not replace the site's responsibility to secure accounts, maintain supported software, configure permissions, protect backups and manage network and hosting security. No security measure can guarantee that information is protected in every deployment.

## Retention and deletion

The application does not create a separate retained copy of the ERPNext source records. The site operator controls the underlying ERPNext records, site logs, backups, retention periods and deletion processes. The application does not provide a separate account or analytics-data deletion service. For a request about data held by a particular ERPNext site, contact that site's operator or administrator.

Downloaded CSV files are outside the application's control after delivery to the browser. Users and site operators are responsible for storing, sharing and deleting those files under their own policies.

## Your choices and questions

Use the site's administrator to ask about access to, correction of or deletion of records stored by that site. Questions about this policy or the application's data handling may be sent to **contact@asysiallc.com**. Do not send passwords, session cookies, API keys, backups or identifiable inventory exports by email.

## Changes

This policy may be updated when the application or its data handling changes. The effective date above identifies this version. The site operator should provide users with the applicable policy and any notices required for its deployment.
