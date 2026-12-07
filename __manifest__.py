{
    "name": "POS Order Merge Guard",
    "version": "18.0.1.0.0",
    "category": "Point of Sale",
    "author": "Muhammad Sultan",
    "summary": "Prevents two distinct POS orders from being merged into one row.",
    "description": """
POS Order Merge Guard
=====================

In restaurant mode, ``pos_restaurant`` widens the open-order lookup to an OR
domain::

    ['|', ('uuid', '=', uuid), '&', ('table_id', '=', table_id), ('state', '=', 'draft')]

A second, genuinely different order for a table that still holds a draft
therefore matches the table branch and is treated as an *update* to the
existing row instead of a new order. ``_process_order()`` then writes the whole
incoming payload onto that row: the survivor takes the second order's
``pos_reference``, keeps the first order's lines and gains the second order's
lines. Two bills collapse into one row.

This module reimplements ``_get_open_order`` so the UUID is authoritative:

* UUID present and known  -> that row (normal update);
* UUID present and unknown -> a new order, never the draft on the table;
* no UUID at all -> the legacy table+draft fallback, logged.

Modern POS terminals always send a UUID, so the fallback no longer decides
anything for a live order. Nothing in core is patched, so Odoo updates do not
revert the fix.
""",
    "depends": ["point_of_sale", "pos_restaurant"],
    "installable": True,
    "application": False,
    "license": "AGPL-3",
}
