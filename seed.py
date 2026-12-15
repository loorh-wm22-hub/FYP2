from datetime import datetime, timezone
from helpers import calculate_order_totals, round_money
from models import Customer, Product, Sale, SaleItem, StockMovement, Supplier, db


def seed_initial_data():
    if Supplier.query.count() > 0:
        return

    suppliers = [
        Supplier(
            name="Pacific Roasters Wholesale",
            contact_person="Hannah Lin",
            email="orders@pacificroasters.com",
            phone="+1 (415) 555-0142",
            address="480 Embarcadero Way, San Francisco, CA",
            lead_time_days=3,
        ),
        Supplier(
            name="Nordic Dairy & Pantry",
            contact_person="Erik Lindqvist",
            email="supply@nordicpantry.com",
            phone="+1 (206) 555-0188",
            address="910 Pike Industrial Blvd, Seattle, WA",
            lead_time_days=2,
        ),
        Supplier(
            name="Artisan Bakery Supply",
            contact_person="Marco Rossi",
            email="marco@artisanbakerysupply.com",
            phone="+1 (503) 555-0163",
            address="214 Alder St, Portland, OR",
            lead_time_days=1,
        ),
        Supplier(
            name="FreshLeaf Tea & Botanicals",
            contact_person="Mei-Ling Tan",
            email="trade@freshleafbotanicals.com",
            phone="+1 (415) 555-0197",
            address="72 Clementina St, San Francisco, CA",
            lead_time_days=4,
        ),
    ]
    db.session.add_all(suppliers)
    db.session.flush()

    products = [
        Product(sku="BEV-101", name="Single Origin Espresso Beans (1kg)", category="Beverages", supplier_id=suppliers[0].id, cost_price=14.50, selling_price=28.00, stock_qty=6, reorder_level=12, unit="bag"),
        Product(sku="BEV-102", name="Cold Brew Reserve Bottle (330ml)", category="Beverages", supplier_id=suppliers[0].id, cost_price=2.10, selling_price=4.75, stock_qty=4, reorder_level=15, unit="bottle"),
        Product(sku="BEV-103", name="Ceremonial Matcha Tin (60g)", category="Beverages", supplier_id=suppliers[3].id, cost_price=13.00, selling_price=26.50, stock_qty=0, reorder_level=8, unit="tin"),
        Product(sku="BEV-104", name="Sparkling Yuzu Tonic (4-Pack)", category="Beverages", supplier_id=suppliers[3].id, cost_price=4.20, selling_price=8.90, stock_qty=28, reorder_level=10, unit="pack"),
        Product(sku="DRY-201", name="Barista Oat Milk (1L)", category="Dairy & Chilled", supplier_id=suppliers[1].id, cost_price=2.25, selling_price=4.50, stock_qty=5, reorder_level=18, unit="carton"),
        Product(sku="DRY-202", name="Grass-Fed Cultured Butter (250g)", category="Dairy & Chilled", supplier_id=suppliers[1].id, cost_price=3.10, selling_price=6.40, stock_qty=24, reorder_level=10, unit="block"),
        Product(sku="PAN-301", name="Wildflower Raw Honey (400g)", category="Pantry & Dry Goods", supplier_id=suppliers[1].id, cost_price=6.40, selling_price=13.50, stock_qty=22, reorder_level=8, unit="jar"),
        Product(sku="PAN-303", name="Extra Virgin Olive Oil (500ml)", category="Pantry & Dry Goods", supplier_id=suppliers[1].id, cost_price=9.20, selling_price=18.90, stock_qty=14, reorder_level=8, unit="bottle"),
        Product(sku="BAK-401", name="Artisan Country Sourdough Loaf", category="Bakery & Snacks", supplier_id=suppliers[2].id, cost_price=3.20, selling_price=7.50, stock_qty=16, reorder_level=10, unit="loaf"),
        Product(sku="BAK-403", name="Roasted Almond Biscotti Tin", category="Bakery & Snacks", supplier_id=suppliers[2].id, cost_price=5.40, selling_price=11.90, stock_qty=7, reorder_level=10, unit="tin"),
    ]
    db.session.add_all(products)
    db.session.flush()

    for p in products:
        db.session.add(
            StockMovement(
                product_id=p.id,
                movement_type="INITIAL",
                quantity_change=p.stock_qty,
                previous_qty=0,
                new_qty=p.stock_qty,
                reference="OPENING-STOCK",
                reason="Initial catalog stock baseline",
            )
        )

    customers = [
        Customer(name="Clara Chen", phone="+1 415-820-1104", email="clara.chen@example.com", loyalty_points=640, total_spent=284.50, visits_count=9),
        Customer(name="Julian Brooks", phone="+1 415-391-4421", email="j.brooks@example.com", loyalty_points=420, total_spent=196.20, visits_count=6),
        Customer(name="Nadia Al-Mansoor", phone="+1 415-712-9032", email="nadia.m@example.com", loyalty_points=890, total_spent=412.80, visits_count=12),
    ]
    db.session.add_all(customers)
    db.session.flush()

    # Sample sales spanning the past 6 months so dashboard charts are populated out of the box
    now = datetime.now(timezone.utc)
    sample_orders = [
        (5, "RCP-HIST-001", customers[0].id, "Card", [(0, 2), (4, 4), (8, 2)]),
        (4, "RCP-HIST-002", customers[2].id, "E-Wallet", [(2, 2), (6, 1), (9, 2)]),
        (3, "RCP-HIST-003", None, "Cash", [(0, 3), (3, 3), (5, 2)]),
        (2, "RCP-HIST-004", customers[1].id, "Card", [(0, 4), (7, 2), (4, 5)]),
        (1, "RCP-HIST-005", customers[0].id, "Card", [(0, 5), (4, 6), (8, 4)]),
        (0, "RCP-HIST-006", customers[2].id, "E-Wallet", [(0, 3), (7, 2), (9, 3)]),
    ]

    for months_ago, receipt_no, cust_id, payment, lines in sample_orders:
        month_index = (now.year * 12 + (now.month - 1)) - months_ago
        year, month_zero = divmod(month_index, 12)
        order_date = datetime(year, month_zero + 1, 12, 14, 30, tzinfo=timezone.utc)

        order_items = [
            {"unit_price": products[idx].selling_price, "quantity": qty}
            for idx, qty in lines
        ]
        totals = calculate_order_totals(order_items)

        sale = Sale(
            receipt_number=receipt_no,
            customer_id=cust_id,
            subtotal=totals["subtotal"],
            discount_amount=totals["discount_amount"],
            tax_amount=totals["tax_amount"],
            total_amount=totals["total_amount"],
            points_earned=totals["points_earned"] if cust_id else 0,
            points_redeemed=0,
            payment_method=payment,
            created_at=order_date,
        )
        db.session.add(sale)
        db.session.flush()

        for idx, qty in lines:
            prod = products[idx]
            db.session.add(
                SaleItem(
                    sale_id=sale.id,
                    product_id=prod.id,
                    product_name=prod.name,
                    sku=prod.sku,
                    quantity=qty,
                    unit_price=prod.selling_price,
                    line_total=round_money(prod.selling_price * qty),
                )
            )

    db.session.commit()
