from datetime import datetime, timezone

TAX_RATE = 0.06
POINTS_DOLLAR_VALUE = 0.01  # 100 loyalty points = $1.00 off
POINTS_PER_DOLLAR = 1


def round_money(amount):
    return round(float(amount) + 1e-9, 2)


def get_stock_status(stock_qty, reorder_level):
    if stock_qty <= 0:
        return "out_of_stock"
    if stock_qty <= reorder_level:
        return "low_stock"
    return "in_stock"


def calculate_order_totals(items, points_to_redeem=0, customer_points=0, tax_rate=TAX_RATE):
    subtotal = sum(
        max(0.0, float(item["unit_price"])) * max(0, int(item["quantity"]))
        for item in items
    )
    subtotal = round_money(subtotal)

    max_points_for_order = int(subtotal / POINTS_DOLLAR_VALUE) if subtotal > 0 else 0
    redeemed = min(
        max(0, int(points_to_redeem)),
        max(0, int(customer_points)),
        max_points_for_order,
    )

    discount = round_money(redeemed * POINTS_DOLLAR_VALUE)
    taxable = round_money(max(0.0, subtotal - discount))
    tax = round_money(taxable * tax_rate)
    total = round_money(taxable + tax)
    earned = int(total * POINTS_PER_DOLLAR)

    return {
        "subtotal": subtotal,
        "points_redeemed": redeemed,
        "discount_amount": discount,
        "tax_amount": tax,
        "total_amount": total,
        "points_earned": earned,
    }


def build_bi_report(sales, products, months_back=6, ref_date=None):
    now = ref_date or datetime.now(timezone.utc)
    products_by_id = {p.id: p for p in products}

    # Prepare monthly buckets in chronological order
    monthly_trends = []
    buckets_by_key = {}
    for offset in range(months_back - 1, -1, -1):
        month_index = (now.year * 12 + (now.month - 1)) - offset
        year, month_zero = divmod(month_index, 12)
        month = month_zero + 1
        key = f"{year:04d}-{month:02d}"
        entry = {
            "month_key": key,
            "label": datetime(year, month, 1).strftime("%b %Y"),
            "revenue": 0.0,
            "transactions": 0,
            "avg_basket": 0.0,
        }
        monthly_trends.append(entry)
        buckets_by_key[key] = entry

    total_revenue = 0.0
    total_cogs = 0.0
    product_stats = {}
    category_totals = {}

    for sale in sales:
        total_revenue += float(sale.total_amount)
        month_key = sale.created_at.strftime("%Y-%m")
        if month_key in buckets_by_key:
            buckets_by_key[month_key]["revenue"] = round_money(
                buckets_by_key[month_key]["revenue"] + float(sale.total_amount)
            )
            buckets_by_key[month_key]["transactions"] += 1

        for item in sale.items:
            product = products_by_id.get(item.product_id)
            unit_cost = float(product.cost_price) if product else float(item.unit_price) * 0.6
            line_cost = unit_cost * int(item.quantity)
            total_cogs += line_cost
            profit = round_money(float(item.line_total) - line_cost)

            if item.product_id not in product_stats:
                product_stats[item.product_id] = {
                    "product_id": item.product_id,
                    "name": product.name if product else item.product_name,
                    "sku": product.sku if product else item.sku,
                    "category": product.category if product else "Uncategorized",
                    "units_sold": 0,
                    "revenue": 0.0,
                    "estimated_profit": 0.0,
                    "stock_qty": product.stock_qty if product else 0,
                    "reorder_level": product.reorder_level if product else 0,
                }

            stat = product_stats[item.product_id]
            stat["units_sold"] += int(item.quantity)
            stat["revenue"] = round_money(stat["revenue"] + float(item.line_total))
            stat["estimated_profit"] = round_money(stat["estimated_profit"] + profit)

            category = product.category if product else "Uncategorized"
            if category not in category_totals:
                category_totals[category] = {"revenue": 0.0, "units_sold": 0}
            category_totals[category]["revenue"] = round_money(
                category_totals[category]["revenue"] + float(item.line_total)
            )
            category_totals[category]["units_sold"] += int(item.quantity)

    for entry in monthly_trends:
        if entry["transactions"] > 0:
            entry["avg_basket"] = round_money(entry["revenue"] / entry["transactions"])

    total_revenue = round_money(total_revenue)
    total_orders = len(sales)
    avg_order_value = round_money(total_revenue / total_orders) if total_orders else 0.0
    gross_margin = (
        round_money(((total_revenue - total_cogs) / total_revenue) * 100)
        if total_revenue > 0
        else 0.0
    )

    in_stock = sum(1 for p in products if get_stock_status(p.stock_qty, p.reorder_level) == "in_stock")
    low_stock = sum(1 for p in products if get_stock_status(p.stock_qty, p.reorder_level) == "low_stock")
    out_of_stock = sum(1 for p in products if get_stock_status(p.stock_qty, p.reorder_level) == "out_of_stock")

    retail_value = round_money(sum(float(p.selling_price) * int(p.stock_qty) for p in products))
    cost_value = round_money(sum(float(p.cost_price) * int(p.stock_qty) for p in products))

    current_rev = monthly_trends[-1]["revenue"] if monthly_trends else 0.0
    previous_rev = monthly_trends[-2]["revenue"] if len(monthly_trends) > 1 else 0.0
    mom_change = (
        round_money(((current_rev - previous_rev) / previous_rev) * 100)
        if previous_rev > 0
        else None
    )

    top_products = sorted(product_stats.values(), key=lambda x: x["revenue"], reverse=True)
    category_sales = sorted(
        [{"category": name, **vals} for name, vals in category_totals.items()],
        key=lambda x: x["revenue"],
        reverse=True,
    )

    return {
        "total_revenue": total_revenue,
        "total_transactions": total_orders,
        "average_order_value": avg_order_value,
        "gross_margin_percent": gross_margin,
        "current_month_revenue": current_rev,
        "month_over_month_percent": mom_change,
        "inventory_retail_value": retail_value,
        "inventory_cost_value": cost_value,
        "in_stock_count": in_stock,
        "low_stock_count": low_stock,
        "out_of_stock_count": out_of_stock,
        "monthly_trends": monthly_trends,
        "top_products": top_products[:8],
        "category_sales": category_sales,
    }


MANAGER_PERMISSIONS = {
    "view_bi_dashboard",
    "manage_users",
    "manage_catalog",
    "view_cost_margins",
    "adjust_inventory_audit",
    "restock_inventory",
    "process_sales",
    "edit_customer_points",
}

STAFF_PERMISSIONS = {
    "restock_inventory",
    "process_sales",
}


def has_permission(role, permission):
    if role == "manager":
        return permission in MANAGER_PERMISSIONS
    if role == "staff":
        return permission in STAFF_PERMISSIONS
    return False


def can_access_view(role, view_name):
    if not role:
        return False
    if view_name == "dashboard":
        return has_permission(role, "view_bi_dashboard")
    if view_name == "users":
        return has_permission(role, "manage_users")
    return True


def validate_user_form(username, full_name, role, password="", require_password=True):
    errors = []
    clean_user = (username or "").strip()
    clean_name = (full_name or "").strip()

    if len(clean_user) < 3 or len(clean_user) > 32 or not all(
        ch.isalnum() or ch in "._-" for ch in clean_user
    ):
        errors.append("Username must be 3-32 characters (letters, numbers, ., _, -).")
    if not clean_name:
        errors.append("Full name is required.")
    if role not in {"manager", "staff"}:
        errors.append("Role must be Manager or Normal Staff.")

    if require_password:
        if len(password or "") < 8:
            errors.append("Password must be at least 8 characters.")
    elif password and len(password) < 8:
        errors.append("New password must be at least 8 characters.")

    return errors

