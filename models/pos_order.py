import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class PosOrder(models.Model):
    _inherit = "pos.order"

    @api.model
    def _get_open_order(self, order):
        uuid = order.get("uuid")
        if uuid:
            # The UUID is authoritative: a known UUID is that exact row, and an
            # unknown one is a brand-new order. Falling back to table+draft here
            # is what merges two different orders into a single row.
            return self.search([("uuid", "=", uuid)], limit=1)

        # Legacy payloads that carry no UUID: the original fallback is still safe.
        table_id = order.get("table_id")
        if table_id and order.get("state") == "draft":
            _logger.info(
                "POS merge guard: uuid-less draft order matched to table %s", table_id
            )
            return self.search(
                [("table_id", "=", table_id), ("state", "=", "draft")], limit=1
            )
        return self.browse()
