# Inventory analytics

Use these functions only from trusted server code with authorized data access. The SQL services bypass document permissions. Never expose them directly. The [Desk dashboard](DASHBOARD.md) checks company, item and warehouse access before aggregation, including donor visibility. Future reports must enforce the same scope.

```python
from asysia_inventory.analytics.engine import Policy
from asysia_inventory.services.analysis import current, historical

series = historical(company, start, end, warehouse=None, item_code=None)
result = current(company, start, policy=Policy(target_days=45, review_days=7))
```

Dates are ISO calendar dates, inclusive. Use historical for a past window. It returns histories keyed by (item_code, warehouse) with ledger evidence before or during the period. Current combines live Bins with ledger activity through site today, treating the partial day as complete. It returns positions with nested history, transfers and residual procurement. For reproducible offline computation call analytics.engine.analyze with a matching dated snapshot, opening rows, movements and optional incoming rows. Supply a single company and consistent stock UOM per item. No transactions are created.

Filters on current restrict the entire comparison set. Run unfiltered for company ABC and cross-warehouse planning. Filtering to one item makes its positive company share 100%. Ledger-only positions participate in ranking. Planning covers only existing Bins. Warehouse and UOM constraints below apply to recommendations. Excluded rows stay in historical analysis.

## Calculations and defaults

1. **History** uses the latest non-cancelled ledger snapshot strictly before start, ordered by posting date, time, creation and name. Each day's last snapshot replaces the prior close, including valuation-only changes. Empty days carry the prior snapshot. If no earlier row exists, the engine can reverse the earliest valid entry of a complete window. Opening quantity equals qty_after_transaction minus actual_qty. Opening value equals stock_value minus stock_value_difference. The result carries opening_source. This assumes ordinary additive ledger entries, correct ordering and no missing movements. Stock Reconciliation can set an absolute balance, and adjustment entries can correct cumulative value. Neither is reversed. Zero movement, incomplete evidence or a residual value above 0.01 at effectively zero quantity also prevents inference. A later receipt cannot resolve an ambiguous first entry. Partial prior snapshots keep their unknown fields. Each average is the arithmetic mean of all daily closes and is unavailable if any corresponding close is unknown. A first-day snapshot can support a full average even with an unknown opening. Negative balances are retained.
2. **Flows** use positive magnitudes for consumption, receipts and directional returns. Transfers and adjustments use signed quantities. Outbound sales, material issues and production inputs count as gross consumption. Inbound sales reversals and inbound Stock Entry returns reduce net consumption. Purchase returns reduce supply only. Purchases and production outputs are receipts. Paired warehouse lines and transfer purposes are internal movements. Opening entries, reconciliations, adjustment flags and unrecognized vouchers are adjustments. Gross cost is minus the sum of consumption ledger value changes. Net cost subtracts inbound return value changes. Missing relevant value changes propagate. Missing movement quantity raises an error. Verify local voucher conventions, especially custom entries, subcontracting and internal sales.
3. **ABC** sorts positive gross cost in company currency descending, breaking ties by item code. The share accumulated before adding the item determines its class, so the crossing item stays in its current class. Defaults are A below 80%, B below 95%, C thereafter. Zero is N. Unknown and negative costs are excluded and unclassified. Company totals combine warehouse costs before ranking. An unknown component invalidates that item's company cost.
4. **XYZ** uses daily gross demand including zeros. Frequency equals positive days divided by calendar days. CV equals population standard deviation divided by daily mean. Defaults are X through 0.5, Y through 1, Z above 1. N indicates no observed demand and undefined CV. Positive frequency below 50% is separately flagged intermittent. Supplementary ADI equals calendar days divided by positive demand days. Positive-size CV² equals population variance of positive daily totals divided by their squared mean. ADI at least 1.32 indicates irregular occurrence and CV² at least 0.49 indicates variable size. The four combinations are smooth (neither), intermittent (occurrence only), erratic (size only) and lumpy (both). Zero positive days gives no demand and one gives insufficient history for size variation. These configurable heuristics leave XYZ unchanged. Daily CV² equals ADI times (1 + positive-size CV²) minus 1. With demand on fewer than half of days, zeros alone force Z at the default cutoff, even for equal issue sizes.
5. **Turnover** equals net consumption cost divided by average inventory value. Negative net cost, missing values or nonpositive average value suppress the ratio. Annual turnover scales by 365 divided by window days. Days inventory equals days divided by positive turnover. Forward coverage equals nonnegative on-hand divided by mean daily gross demand. No demand gives undefined coverage. Annual demand equals daily mean times year days.
6. **Excess** uses on-hand less protected reservations as detailed below. Target equals item safety stock plus daily demand times the longest of lead, review and target days (default 60 target days). Positive available surplus times current valuation rate estimates releasable value. Missing or negative rates yield unknown value. Existing Bin extraction coalesces missing rates to zero. Inactivity counts days since last gross demand, bounded by the observation window. At 30 days mark slow, at 90 nonmoving. Without observed demand a shorter window than 30 days is insufficient evidence. Review surplus for transfer or order deferral.
7. **Risk** uses constant daily gross demand and a horizon of at least one review day or lead time, whichever is longer, rounded up. Missing or negative item lead and safety settings default to zero per warehouse. Submitted open supplier PO lines contribute (ordered minus received) times conversion factor, excluding direct supplier deliveries. Positive dated quantities arrive before demand on the due day. Past, same-day and undated amounts are reported as excluded. Incoming quantity reports only the horizon, while the depletion forecast uses all future scheduled receipts. No planned or requested supply is assumed. The first projected nonpositive close gives the stockout date. Existing deficits or empty stock with demand use today. Zero demand without a deficit gives no date. Shortage is the positive gap between safety and the lowest available balance from now through the horizon. Critical means depletion within the horizon or configured critical alert window. High means a safety gap or depletion within the configured high alert window. Otherwise the result is low or no demand. Both additional alert windows default to zero. Exact depletion at zero safety can trigger review with zero gap.
8. **Transfers** process critical shortages first, then earliest depletion, larger shortage and warehouse name. Donors are ordered by initial excess descending then name. Each move consumes the smaller of remaining donor excess and unmet need for the same company, item and UOM. Only physical surplus is transferable. Remaining gaps become procurement suggestions. For a whole-number stock UOM, floor each donor surplus separately and round the recipient gap up once before transfers. Purchase only the residual. Raw shortages and excess retain full precision. Recommendations assume immediate delivery and stock UOM. Check alternate purchase UOM, pack sizes, transit, batch and serial constraints, minimum orders and fresh balances before acting.

Observed issues can understate unconstrained demand during stockouts. Returns, reservations and future receipts may overlap forecast demand or change after extraction. Check data freshness, future postings and reposts. Memory scales with positions times days. The opening query uses SQL window functions and requires a compatible database. See [the version matrix](COMPATIBILITY.md) for WIP sources and reservation fields.

## Planning safeguards

Use exact ERPNext warehouse IDs. Omit a directional list to allow all otherwise eligible warehouses. An empty list disables that direction. Destination eligibility also controls procurement suggestions.

```python
from asysia_inventory.analytics.planning import WarehouseRules

rules = WarehouseRules(sources=source_ids, destinations=destination_ids, restricted=blocked_ids)
policy = Policy(warehouses=rules, adi_limit=1.32, cv2_limit=0.49)
```

Restrictions override allowlists. Block disabled items and warehouses, rejected locations, company default WIP, active submitted work order WIP, explicit restrictions and recognizable WIP, rejected or restricted English names and types. Configure local aliases and other restricted locations explicitly. SQL rows lacking UOM metadata cannot participate. Offline callers must supply the ERPNext must_be_whole_number flag for integer stock units. Omitting the flag retains fractional behavior for legacy offline inputs.

Live planning sums positive outstanding submitted Stock Reservation Entries by item, warehouse and voucher type after deducting delivery on v15 and delivery, transfer and consumption on v16 and v17. For each of sales, work orders, subcontracting and production plans, protect the larger of the matching Bin commitment and hard reservation. Add unmatched categories and apply Bin reserved_stock as a minimum. This assumes overlap within a category and does not prove individual voucher identity. A mismatch between live reservation entries and Bin reserved_stock above 0.000001 blocks recommendations for that position. Without category evidence, offline inputs use the larger of total Bin commitments and reserved_stock. Allocation is per run and does not lock or reserve stock in ERPNext.

## Verification

Run from the application root with `python3 -m unittest discover -v`. The in-memory SQLite fixture adapts parameter syntax and mocks Frappe. It cannot verify MariaDB or live posting semantics.

Run these read-only checks from a compatible Frappe bench. Replace the placeholders with a permitted site and company.

```bash
bench --site "$SITE" execute asysia_inventory.tests.site_check.verify --kwargs '{"company":"Your Company","days":181}'
```

The read-only check compares known final ledger quantities and values to Bins and checks donor and shortage totals. Investigate unknown balances separately. Compare sample openings and daily closes against ERPNext Stock Balance and Stock Ledger, review movement mappings against source vouchers, and confirm scheduled receipts against open purchase orders before relying on recommendations.


Run the read-only ledger audit with an explicit company and inclusive date window. You may optionally provide a `reference` mapping of metric names to numeric expected values; without it, the audit reports ledger reconciliation and analytics checks without comparing against an external snapshot. It compares current Bin and reservation balances separately from historical analysis. The historical scenario uses current warehouse rules, UOM and item settings without backdating reservations or incoming orders. Inspect opening sources, the Z sparsity count, and ADI / CV² distributions. Missing historical balances still require review.

```bash
bench --site "$SITE" execute asysia_inventory.tests.validate_demo.run --kwargs '{"company":"Your Company","start":"YYYY-MM-DD","end":"YYYY-MM-DD"}'
```

## Demand periods and advisory strategies

Daily remains the default. The dashboard may sum daily gross demand into ISO Monday–Sunday weeks or calendar months. Each calendar bucket intersecting the window is included, including zero totals. Partial first and last periods use observed sums without extrapolation, which can increase measured variability. The dashboard reports their count. A single observed positive weekly or monthly bucket has insufficient history for XYZ and displays a question mark in the matrix. Zero demand remains N. For compatibility the daily calculation still reports X for a single positive day. Treat it as weak evidence. More complete periods improve interpretation.

ADI uses the number of observed buckets divided by the number with positive demand. Size CV² uses the population variance of positive bucket totals divided by their squared mean. It needs two positive buckets. The existing ADI and size thresholds apply to the selected grain. No positive bucket means undefined ADI and CV². The daily demand rate, turnover, inactivity, ABC, reservations, risk and transfer quantities remain on the original daily basis.

The warehouse ABC × XYZ matrix offers advisory inventory strategies. AX favors close monitoring and steady replenishment, AY reviews swings and supplier time, and AZ checks actual requirements before committing capital. BX reviews fixed reorder points, BY adapts buffers and BZ reviews intermittent orders and internal surplus. CX considers periodic replenishment, CY reviews order frequency and CZ favors demand-triggered purchases. N calls for a dormant stock review. Unknown classification evidence produces no combined strategy. These suggestions never override the allocation policy or create ERPNext documents.

See [the dashboard guide](DASHBOARD.md) for cost provenance, timing, aggregation and the difference between projected purchasing and inventory carrying value.

### Procurement checks

Each eligible warehouse must receive its requirement exactly once across internal transfers and residual purchases. Round the requirement up for whole stock units before subtracting allocations. Reject duplicate routes, duplicate purchase destinations and donor overruns. The analytical residual gap remains unrounded. Item minimums are advisory only.

Purchase cost equals suggested stock units times the latest authorized positive inbound base net rate divided by its positive conversion factor. See DASHBOARD.md for document matching and order status. The read-only bench function `asysia_inventory.tests.site_check.procurement` accepts company, start, end and optional warehouse, item_group and item_code filters. Compare counts only with exports using the same scope, permissions, policies and snapshot.
