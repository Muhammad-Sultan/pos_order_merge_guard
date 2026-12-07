# -*- coding: utf-8 -*-
import uuid as uuidlib

from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestPosOrderMergeGuard(TransactionCase):
    """Regression tests for the pos_restaurant open-order merge defect.

    Core widens the lookup to an OR of (uuid) and (table_id + draft). An order
    that carries a UUID unknown to the server therefore still matches the draft
    sitting on the same table and is written onto that row. The guard makes the
    UUID authoritative and keeps the table+draft fallback for uuid-less
    payloads only.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.config = cls.env["pos.config"].create({
            "name": "Merge Guard POS",
            "module_pos_restaurant": True,
            "iface_splitbill": True,
        })
        cls.floor = cls.env["restaurant.floor"].create({
            "name": "Guard Floor",
            "pos_config_ids": [(4, cls.config.id)],
        })
        cls.table = cls.env["restaurant.table"].create({
            "table_number": 1,
            "floor_id": cls.floor.id,
            "seats": 4,
        })
        cls.product = cls.env["product.product"].create({
            "name": "Merge Guard Item",
            "available_in_pos": True,
            "list_price": 100.0,
            "type": "consu",
        })

        cls.session = cls.env["pos.session"].create({"config_id": cls.config.id})
        cls.session.set_opening_control(0, None)

        # Nothing guarantees a payment method exists: _default_payment_methods()
        # filters on split_transactions and a matching currency, and can come back
        # empty on a database without a chart of accounts. Assert here so a missing
        # method reads as a fixture problem rather than a NOT NULL failure deep in
        # pos.payment.create.
        #
        # Raised explicitly rather than cls.assertTrue(cond, msg): this is a
        # classmethod, so cls.assertTrue does not bind cls to self, making cond the
        # self argument and msg the expression, which is always truthy.
        cls.payment_method = cls.config.payment_method_ids[:1]
        if not cls.payment_method:
            raise AssertionError("Test config needs a payment method")

    def _line(self, price, qty=1, line_uuid=None):
        return (0, 0, {
            "uuid": line_uuid or str(uuidlib.uuid4()),
            "product_id": self.product.id,
            "qty": qty,
            "price_unit": price,
            "price_subtotal": price * qty,
            "price_subtotal_incl": price * qty,
            "name": "Line",
            "full_product_name": "Line",
            "tax_ids": [(6, 0, [])],
        })

    def _payload(self, reference, order_uuid=None, table_id=None, state="draft", price=100.0):
        payload = {
            "access_token": str(uuidlib.uuid4()).replace("-", ""),
            "name": reference,
            "pos_reference": reference,
            "session_id": self.session.id,
            "config_id": self.config.id,
            "table_id": self.table.id if table_id is None else table_id,
            "state": state,
            "sequence_number": 1,
            "amount_total": price,
            "amount_tax": 0.0,
            "amount_paid": 0.0,
            "amount_return": 0.0,
            "lines": [self._line(price)],
            "payment_ids": [],
        }
        if order_uuid:
            payload["uuid"] = order_uuid
        return payload

    # ------------------------------------------------------------------
    # _get_open_order contract
    # ------------------------------------------------------------------

    def test_unknown_uuid_does_not_match_table_draft(self):
        """A different order on a busy table must not resolve to the draft."""
        existing = self.env["pos.order"].create({
            "uuid": "order-a",
            "pos_reference": "Order A",
            "session_id": self.session.id,
            "table_id": self.table.id,
            "state": "draft",
            "amount_total": 100.0,
            "amount_tax": 0.0,
            "amount_paid": 0.0,
            "amount_return": 0.0,
        })

        resolved = self.env["pos.order"]._get_open_order({
            "uuid": "order-b",
            "table_id": self.table.id,
            "state": "draft",
            "session_id": self.session.id,
        })
        self.assertFalse(
            resolved,
            "An unknown UUID must resolve to no row, not to the draft on the same table.",
        )
        self.assertNotEqual(resolved, existing)

    def test_known_uuid_resolves_to_its_row(self):
        existing = self.env["pos.order"].create({
            "uuid": "order-known",
            "pos_reference": "Order Known",
            "session_id": self.session.id,
            "table_id": self.table.id,
            "state": "draft",
            "amount_total": 100.0,
            "amount_tax": 0.0,
            "amount_paid": 0.0,
            "amount_return": 0.0,
        })

        resolved = self.env["pos.order"]._get_open_order({
            "uuid": "order-known",
            "table_id": self.table.id,
            "state": "draft",
            "session_id": self.session.id,
        })
        self.assertEqual(resolved, existing)

    def test_uuid_less_draft_still_uses_table_fallback(self):
        """The legacy path must stay reachable for payloads with no UUID at all."""
        existing = self.env["pos.order"].create({
            "uuid": "legacy-row",
            "pos_reference": "Order Legacy",
            "session_id": self.session.id,
            "table_id": self.table.id,
            "state": "draft",
            "amount_total": 100.0,
            "amount_tax": 0.0,
            "amount_paid": 0.0,
            "amount_return": 0.0,
        })

        resolved = self.env["pos.order"]._get_open_order({
            "table_id": self.table.id,
            "state": "draft",
            "session_id": self.session.id,
        })
        self.assertEqual(resolved, existing)

    def test_uuid_less_non_draft_does_not_use_fallback(self):
        self.env["pos.order"].create({
            "uuid": "paid-row",
            "pos_reference": "Order Paid",
            "session_id": self.session.id,
            "table_id": self.table.id,
            "state": "draft",
            "amount_total": 100.0,
            "amount_tax": 0.0,
            "amount_paid": 0.0,
            "amount_return": 0.0,
        })
        resolved = self.env["pos.order"]._get_open_order({
            "table_id": self.table.id,
            "state": "paid",
            "session_id": self.session.id,
        })
        self.assertFalse(resolved)

    # ------------------------------------------------------------------
    # End-to-end sync
    # ------------------------------------------------------------------

    def test_two_orders_same_table_stay_separate(self):
        uuid_a = str(uuidlib.uuid4())
        uuid_b = str(uuidlib.uuid4())

        res_a = self.env["pos.order"].sync_from_ui([
            self._payload("Order 00001-001-0001", order_uuid=uuid_a, price=100.0)
        ])
        res_b = self.env["pos.order"].sync_from_ui([
            self._payload("Order 00001-001-0002", order_uuid=uuid_b, price=250.0)
        ])

        id_a = res_a["pos.order"][0]["id"]
        id_b = res_b["pos.order"][0]["id"]
        self.assertNotEqual(
            id_a, id_b, "Two different UUIDs on the same table must produce two orders."
        )

        order_a = self.env["pos.order"].browse(id_a)
        order_b = self.env["pos.order"].browse(id_b)
        self.assertEqual(order_a.uuid, uuid_a)
        self.assertEqual(order_b.uuid, uuid_b)
        self.assertEqual(order_a.pos_reference, "Order 00001-001-0001")
        self.assertEqual(order_b.pos_reference, "Order 00001-001-0002")
        self.assertEqual(len(order_a.lines), 1)
        self.assertEqual(len(order_b.lines), 1)
        self.assertEqual(order_a.amount_total, 100.0)
        self.assertEqual(order_b.amount_total, 250.0)

    def test_same_uuid_updates_in_place(self):
        """Regression: a genuine update of one order must still update one row."""
        order_uuid = str(uuidlib.uuid4())
        res_first = self.env["pos.order"].sync_from_ui([
            self._payload("Order 00001-002-0001", order_uuid=order_uuid, price=100.0)
        ])
        order_id = res_first["pos.order"][0]["id"]
        order = self.env["pos.order"].browse(order_id)
        existing_line = order.lines

        # The frontend resends every line: existing rows as (1, id, vals), new
        # ones as (0, 0, vals).
        second = self._payload("Order 00001-002-0001", order_uuid=order_uuid, price=100.0)
        second["lines"] = [
            (1, existing_line.id, {"qty": 2, "price_subtotal": 200.0, "price_subtotal_incl": 200.0}),
        ]
        second["amount_total"] = 200.0
        res_second = self.env["pos.order"].sync_from_ui([second])

        self.assertEqual(res_second["pos.order"][0]["id"], order_id)
        order = self.env["pos.order"].browse(order_id)
        self.assertEqual(len(order.lines), 1)
        self.assertEqual(order.lines.qty, 2.0)
        self.assertEqual(order.amount_total, 200.0)
        self.assertEqual(
            self.env["pos.order"].search_count([("uuid", "=", order_uuid)]), 1
        )

    def test_draft_settled_later_keeps_its_own_row(self):
        """An order that is punched as a draft and settled later keeps one row.

        Restaurant and delivery workflows create the order as a draft first and
        pay for it minutes later, from the same terminal or another one. The
        settle carries the same UUID, so it must update the row the draft
        already occupies. If it were treated as a new order the draft would be
        left orphaned on the table and the paid order would appear twice.
        """
        order_uuid = str(uuidlib.uuid4())

        # 1. The order is punched and synced as a draft.
        draft = self._payload("Order 00001-003-0001", order_uuid=order_uuid, price=100.0)
        draft_id = self.env["pos.order"].sync_from_ui([draft])["pos.order"][0]["id"]

        order = self.env["pos.order"].browse(draft_id)
        self.assertEqual(order.state, "draft")
        self.assertEqual(order.uuid, order_uuid)

        # 2. Later, the same order is settled, still carrying its own UUID.
        settled = self._payload("Order 00001-003-0001", order_uuid=order_uuid, price=100.0)
        settled["state"] = "paid"
        settled["lines"] = [
            (1, order.lines.id, {"qty": 1, "price_subtotal": 100.0, "price_subtotal_incl": 100.0}),
        ]
        settled["amount_paid"] = 100.0
        settled["payment_ids"] = [(0, 0, {
            "uuid": str(uuidlib.uuid4()),
            "amount": 100.0,
            "payment_method_id": self.payment_method.id,
        })]

        res = self.env["pos.order"].sync_from_ui([settled])
        settled_id = res["pos.order"][0]["id"]

        self.assertEqual(
            settled_id, draft_id,
            "Settling a draft must update the draft's own row, not create a new one.",
        )
        order = self.env["pos.order"].browse(draft_id)
        self.assertEqual(order.state, "paid")
        self.assertEqual(order.uuid, order_uuid, "The UUID must survive the settle.")
        self.assertEqual(len(order.lines), 1, "The settle must not duplicate lines.")
        self.assertEqual(order.amount_total, 100.0)
        self.assertEqual(order.amount_paid, 100.0)
        self.assertEqual(
            self.env["pos.order"].search_count([("uuid", "=", order_uuid)]), 1,
            "Exactly one row must carry this UUID after settling.",
        )
