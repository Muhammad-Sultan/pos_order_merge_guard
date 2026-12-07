# POS Order Merge Guard

Odoo 18 addon that stops Point of Sale from merging two different restaurant orders into
one `pos.order` row when both are open on the same table.

![icon](static/description/icon.png)

## The problem

`pos_restaurant/models/pos_order.py` resolves the open order with an OR domain:

```python
domain += ['|', ('uuid', '=', order.get('uuid')),
           '&', ('table_id', '=', order.get('table_id')), ('state', '=', 'draft')]
```

If the incoming order carries a UUID the server does not know, the first branch fails but
the second still matches any draft on that table. `_process_order()` then writes the whole
payload onto that row: the survivor takes the second order's `pos_reference`, keeps the
first order's lines and gains the second order's lines.

Two orders, two UUIDs, one table, Odoo 18 without this module:

```
order A -> pos.order 10710
order B -> pos.order 10710        same row
lines on A      : 2               both orders' items
pos_reference   : 'Order ...0002' B overwrote A
rows with B uuid : 0              B has no row of its own
```

That breaks refunds (which resolve by UUID to the merged row), rider assignment on
delivery orders, kitchen tickets and stock attribution.

Plain `point_of_sale` only searches by UUID, so this is specific to restaurant mode. The
override does not exist in 17.0; it arrived with the 18.0 sync rework.

## The fix

The UUID decides. The table fallback is kept only for payloads that carry no UUID.

| Incoming payload | Behaviour |
| --- | --- |
| UUID known to the server | that row, normal update |
| UUID not known | a new order, never the draft on the table |
| no UUID, draft, has table | original table fallback, logged |

Modern terminals always send one (`pos_order.js`: `this.uuid = vals.uuid ? vals.uuid : uuidv4()`),
so the fallback no longer decides anything for a live order.

Nothing in core is patched. It is an addon overriding one method, so an Odoo update cannot
revert it and uninstalling restores stock behaviour.

## Install

Put the directory on `addons_path` and install **POS Order Merge Guard** from Apps.

Depends on `point_of_sale` and `pos_restaurant`. No configuration, no new fields.

## Tests

```
odoo-bin -c odoo.conf -d <db> -i pos_order_merge_guard \
    --test-enable --test-tags /pos_order_merge_guard --stop-after-init
```

Seven tests covering the lookup contract (known, unknown and missing UUID), two orders on
one table staying separate, an in-place update still updating one row, and a draft settled
later keeping its own row.

Also run against 137 tests from the Point of Sale order suite with this module installed,
no regressions.

## Caveat

A terminal old enough to sync orders without a UUID still takes the legacy fallback and can
merge. Check before relying on this as a complete guard.

## License

AGPL-3. See [LICENSE](LICENSE).

---

**Keywords:** odoo pos order merge, odoo duplicate pos order, pos_restaurant bug, odoo 18
point of sale, restaurant table orders, odoo pos wrong refund, odoo pos order collision
