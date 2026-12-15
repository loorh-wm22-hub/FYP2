import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from helpers import (
    build_bi_report,
    calculate_order_totals,
    can_access_view,
    get_stock_status,
    has_permission,
    validate_user_form,
)


class RetailHelpersTestCase(unittest.TestCase):
    def test_stock_status_thresholds(self):
        self.assertEqual(get_stock_status(0, 10), "out_of_stock")
        self.assertEqual(get_stock_status(5, 10), "low_stock")
        self.assertEqual(get_stock_status(15, 10), "in_stock")

    def test_order_totals_with_loyalty_points(self):
        result = calculate_order_totals(
            items=[{"unit_price": 12.50, "quantity": 2}, {"unit_price": 5.00, "quantity": 1}],
            points_to_redeem=500,
            customer_points=650,
        )
        self.assertEqual(result["subtotal"], 30.00)
        self.assertEqual(result["points_redeemed"], 500)
        self.assertEqual(result["discount_amount"], 5.00)
        self.assertEqual(result["tax_amount"], 1.50)
        self.assertEqual(result["total_amount"], 26.50)
        self.assertEqual(result["points_earned"], 26)

    def test_bi_report_aggregation(self):
        products = [
            SimpleNamespace(id=1, sku="ESP-01", name="Espresso", category="Beverages", cost_price=10.0, selling_price=20.0, stock_qty=15, reorder_level=10),
            SimpleNamespace(id=2, sku="OAT-02", name="Oat Milk", category="Dairy", cost_price=2.0, selling_price=4.0, stock_qty=3, reorder_level=8),
        ]
        sales = [
            SimpleNamespace(
                id=1,
                total_amount=42.40,
                created_at=datetime(2026, 12, 5, tzinfo=timezone.utc),
                items=[
                    SimpleNamespace(product_id=1, product_name="Espresso", sku="ESP-01", quantity=2, unit_price=20.0, line_total=40.0)
                ],
            )
        ]
        bi = build_bi_report(
            sales,
            products,
            months_back=3,
            ref_date=datetime(2026, 12, 15, tzinfo=timezone.utc),
        )
        self.assertEqual(bi["total_revenue"], 42.40)
        self.assertEqual(bi["in_stock_count"], 1)
        self.assertEqual(bi["low_stock_count"], 1)
        self.assertEqual(bi["top_products"][0]["sku"], "ESP-01")

    def test_role_permissions_and_user_validation(self):
        self.assertTrue(has_permission("manager", "view_bi_dashboard"))
        self.assertTrue(has_permission("manager", "manage_users"))
        self.assertFalse(has_permission("staff", "view_bi_dashboard"))
        self.assertFalse(has_permission("staff", "manage_users"))
        self.assertFalse(has_permission("staff", "manage_catalog"))
        self.assertTrue(has_permission("staff", "process_sales"))

        self.assertTrue(can_access_view("manager", "dashboard"))
        self.assertFalse(can_access_view("staff", "dashboard"))
        self.assertFalse(can_access_view("staff", "users"))
        self.assertTrue(can_access_view("staff", "pos"))

        errs = validate_user_form("a", "", "invalid", "123", require_password=True)
        self.assertEqual(len(errs), 4)
        self.assertEqual(validate_user_form("staff01", "Bob Lee", "staff", "", require_password=False), [])


if __name__ == "__main__":
    unittest.main()
