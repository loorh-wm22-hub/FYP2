import os
import secrets
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, flash, g, jsonify, redirect, render_template, request, session, url_for

from helpers import (
    build_bi_report,
    calculate_order_totals,
    has_permission,
    round_money,
    validate_user_form,
)
from models import Customer, Product, Sale, SaleItem, StockMovement, Supplier, User, db
from seed import seed_initial_data


def create_app():
    app = Flask(__name__)

    base_dir = os.path.abspath(os.path.dirname(__file__))
    db_path = os.path.join(base_dir, "retail_fyp.db")

    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

    db.init_app(app)

    with app.app_context():
        db.create_all()
        seed_initial_data()

    @app.before_request
    def load_current_user():
        user_id = session.get("user_id")
        g.current_user = None
        if user_id:
            user = User.query.get(user_id)
            if user and user.is_active:
                g.current_user = user
            else:
                session.pop("user_id", None)

    def login_required(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            if User.query.count() == 0:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Initial manager setup required."}), 401
                return redirect(url_for("setup_view"))
            if g.current_user is None:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Authentication required."}), 401
                return redirect(url_for("login_view"))
            return view_func(*args, **kwargs)

        return wrapped

    def manager_required(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            if g.current_user.role != "manager":
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Manager permission required."}), 403
                flash("Manager access is required for that section.", "warning")
                return redirect(url_for("pos_view"))
            return view_func(*args, **kwargs)

        return wrapped

    @app.context_processor
    def inject_template_context():
        user = getattr(g, "current_user", None)
        role = user.role if user else None
        low_count = 0
        if user:
            low_count = Product.query.filter(
                Product.is_active.is_(True),
                Product.stock_qty <= Product.reorder_level,
            ).count()
        return {
            "current_user": user,
            "global_low_stock_count": low_count,
            "can_view_bi": has_permission(role, "view_bi_dashboard"),
            "can_manage_users": has_permission(role, "manage_users"),
            "can_manage_catalog": has_permission(role, "manage_catalog"),
            "can_audit_adjust": has_permission(role, "adjust_inventory_audit"),
            "can_edit_customers": has_permission(role, "edit_customer_points"),
        }

    # --- Authentication & First-Run Setup ---
    @app.route("/setup", methods=["GET", "POST"])
    def setup_view():
        if User.query.count() > 0:
            return redirect(url_for("login_view"))

        if request.method == "POST":
            full_name = (request.form.get("full_name") or "").strip()
            username = (request.form.get("username") or "").strip().lower()
            password = request.form.get("password") or ""
            confirm = request.form.get("confirm_password") or ""

            errors = validate_user_form(username, full_name, "manager", password, require_password=True)
            if password != confirm:
                errors.append("Passwords do not match.")

            if errors:
                for msg in errors:
                    flash(msg, "danger")
                return render_template("setup.html")

            manager = User(
                username=username,
                full_name=full_name,
                role="manager",
                is_active=True,
                last_login_at=datetime.now(timezone.utc),
            )
            manager.set_password(password)
            db.session.add(manager)
            db.session.commit()

            session["user_id"] = manager.id
            flash("Initial Manager account created.", "success")
            return redirect(url_for("dashboard"))

        return render_template("setup.html")

    @app.route("/login", methods=["GET", "POST"])
    def login_view():
        if User.query.count() == 0:
            return redirect(url_for("setup_view"))
        if g.current_user is not None:
            return redirect(url_for("dashboard" if g.current_user.role == "manager" else "pos_view"))

        if request.method == "POST":
            username = (request.form.get("username") or "").strip().lower()
            password = request.form.get("password") or ""

            user = User.query.filter(db.func.lower(User.username) == username).first()
            if not user or not user.check_password(password):
                flash("Invalid username or password.", "danger")
                return render_template("login.html")
            if not user.is_active:
                flash("This account has been deactivated. Contact a manager.", "danger")
                return render_template("login.html")

            user.last_login_at = datetime.now(timezone.utc)
            db.session.commit()
            session["user_id"] = user.id
            return redirect(url_for("dashboard" if user.role == "manager" else "pos_view"))

        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    def logout_view():
        session.clear()
        flash("You have signed out.", "info")
        return redirect(url_for("login_view"))

    # --- BI Dashboard (Manager Only) ---
    @app.route("/")
    @manager_required
    def dashboard():
        products = Product.query.filter_by(is_active=True).order_by(Product.name.asc()).all()
        sales = Sale.query.order_by(Sale.created_at.desc()).all()
        bi_summary = build_bi_report(sales, products, months_back=6)
        alert_products = sorted(
            [p for p in products if p.stock_qty <= p.reorder_level],
            key=lambda p: p.stock_qty,
        )
        return render_template(
            "dashboard.html",
            active_page="dashboard",
            bi=bi_summary,
            alert_products=alert_products[:5],
            total_skus=len(products),
        )

    # --- User & Role Management (Manager Only) ---
    @app.route("/users")
    @manager_required
    def users_view():
        users = User.query.order_by(User.role.asc(), User.full_name.asc()).all()
        return render_template(
            "users.html",
            active_page="users",
            users=users,
        )

    @app.route("/users/add", methods=["POST"])
    @manager_required
    def add_user():
        full_name = (request.form.get("full_name") or "").strip()
        username = (request.form.get("username") or "").strip().lower()
        role = (request.form.get("role") or "staff").strip().lower()
        password = request.form.get("password") or ""

        errors = validate_user_form(username, full_name, role, password, require_password=True)
        if errors:
            for msg in errors:
                flash(msg, "danger")
            return redirect(url_for("users_view"))

        if User.query.filter(db.func.lower(User.username) == username).first():
            flash(f'Username "{username}" is already taken.', "danger")
            return redirect(url_for("users_view"))

        new_user = User(username=username, full_name=full_name, role=role, is_active=True)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        flash(f'Created {new_user.role_label} account "{full_name}".', "success")
        return redirect(url_for("users_view"))

    @app.route("/users/<int:user_id>/edit", methods=["POST"])
    @manager_required
    def edit_user(user_id):
        target = User.query.get_or_404(user_id)
        full_name = (request.form.get("full_name") or "").strip()
        username = (request.form.get("username") or "").strip().lower()
        role = (request.form.get("role") or target.role).strip().lower()
        password = request.form.get("password") or ""
        is_active = request.form.get("is_active") == "on"

        if target.id == g.current_user.id:
            role = "manager"
            is_active = True

        errors = validate_user_form(username, full_name, role, password, require_password=False)
        if errors:
            for msg in errors:
                flash(msg, "danger")
            return redirect(url_for("users_view"))

        other_active_managers = User.query.filter(
            User.role == "manager", User.is_active.is_(True), User.id != target.id
        ).count()
        if target.role == "manager" and (role != "manager" or not is_active) and other_active_managers == 0:
            flash("At least one active Manager account must remain.", "danger")
            return redirect(url_for("users_view"))

        dup = User.query.filter(db.func.lower(User.username) == username, User.id != target.id).first()
        if dup:
            flash(f'Username "{username}" is already in use.', "danger")
            return redirect(url_for("users_view"))

        target.full_name = full_name
        target.username = username
        target.role = role
        target.is_active = is_active
        if password:
            target.set_password(password)

        db.session.commit()
        flash(f'Updated account "{full_name}".', "success")
        return redirect(url_for("users_view"))

    @app.route("/users/<int:user_id>/delete", methods=["POST"])
    @manager_required
    def delete_user(user_id):
        target = User.query.get_or_404(user_id)
        if target.id == g.current_user.id:
            flash("You cannot delete your currently signed-in account.", "danger")
            return redirect(url_for("users_view"))

        if target.role == "manager" and target.is_active:
            other_active_managers = User.query.filter(
                User.role == "manager", User.is_active.is_(True), User.id != target.id
            ).count()
            if other_active_managers == 0:
                flash("Cannot delete the only active Manager account.", "danger")
                return redirect(url_for("users_view"))

        db.session.delete(target)
        db.session.commit()
        flash(f'Deleted user "{target.full_name}".', "success")
        return redirect(url_for("users_view"))

    # --- Products & Suppliers ---
    @app.route("/products")
    @login_required
    def products_view():
        products = Product.query.filter_by(is_active=True).order_by(Product.name.asc()).all()
        suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
        categories = sorted({p.category for p in products})
        return render_template(
            "products.html",
            active_page="products",
            products=products,
            suppliers=suppliers,
            categories=categories,
        )

    @app.route("/products/add", methods=["POST"])
    @manager_required
    def add_product():
        sku = (request.form.get("sku") or "").strip().upper()
        name = (request.form.get("name") or "").strip()
        category = (request.form.get("category") or "").strip()
        supplier_raw = request.form.get("supplier_id") or ""
        unit = (request.form.get("unit") or "pcs").strip() or "pcs"

        try:
            cost_price = float(request.form.get("cost_price", ""))
            selling_price = float(request.form.get("selling_price", ""))
            stock_qty = int(request.form.get("stock_qty", ""))
            reorder_level = int(request.form.get("reorder_level", ""))
        except ValueError:
            flash("Please enter valid numeric values for price and stock fields.", "danger")
            return redirect(url_for("products_view"))

        if (
            not sku
            or not name
            or not category
            or cost_price < 0
            or selling_price <= 0
            or stock_qty < 0
            or reorder_level < 0
        ):
            flash("All required product fields must be valid and non-negative.", "danger")
            return redirect(url_for("products_view"))

        if Product.query.filter(db.func.upper(Product.sku) == sku).first():
            flash(f'SKU "{sku}" already exists.', "danger")
            return redirect(url_for("products_view"))

        supplier_id = int(supplier_raw) if supplier_raw.isdigit() else None
        product = Product(
            sku=sku,
            name=name,
            category=category,
            supplier_id=supplier_id,
            cost_price=round_money(cost_price),
            selling_price=round_money(selling_price),
            stock_qty=stock_qty,
            reorder_level=reorder_level,
            unit=unit,
        )
        db.session.add(product)
        db.session.flush()

        if stock_qty > 0:
            db.session.add(
                StockMovement(
                    product_id=product.id,
                    movement_type="INITIAL",
                    quantity_change=stock_qty,
                    previous_qty=0,
                    new_qty=stock_qty,
                    reference="NEW-SKU",
                    reason="Opening stock on product creation",
                )
            )

        db.session.commit()
        flash(f'Product "{name}" added successfully.', "success")
        return redirect(url_for("products_view"))

    @app.route("/products/<int:product_id>/edit", methods=["POST"])
    @manager_required
    def edit_product(product_id):
        product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
        sku = (request.form.get("sku") or "").strip().upper()
        name = (request.form.get("name") or "").strip()
        category = (request.form.get("category") or "").strip()
        supplier_raw = request.form.get("supplier_id") or ""
        unit = (request.form.get("unit") or "pcs").strip() or "pcs"

        try:
            cost_price = float(request.form.get("cost_price", ""))
            selling_price = float(request.form.get("selling_price", ""))
            stock_qty = int(request.form.get("stock_qty", ""))
            reorder_level = int(request.form.get("reorder_level", ""))
        except ValueError:
            flash("Invalid numeric values provided.", "danger")
            return redirect(url_for("products_view"))

        if (
            not sku
            or not name
            or not category
            or cost_price < 0
            or selling_price <= 0
            or stock_qty < 0
            or reorder_level < 0
        ):
            flash("All required product fields must be valid.", "danger")
            return redirect(url_for("products_view"))

        duplicate = Product.query.filter(
            db.func.upper(Product.sku) == sku, Product.id != product_id
        ).first()
        if duplicate:
            flash(f'Another product already uses SKU "{sku}".', "danger")
            return redirect(url_for("products_view"))

        prev_qty = product.stock_qty
        product.sku = sku
        product.name = name
        product.category = category
        product.supplier_id = int(supplier_raw) if supplier_raw.isdigit() else None
        product.cost_price = round_money(cost_price)
        product.selling_price = round_money(selling_price)
        product.stock_qty = stock_qty
        product.reorder_level = reorder_level
        product.unit = unit

        if stock_qty != prev_qty:
            db.session.add(
                StockMovement(
                    product_id=product.id,
                    movement_type="ADJUSTMENT",
                    quantity_change=stock_qty - prev_qty,
                    previous_qty=prev_qty,
                    new_qty=stock_qty,
                    reference="CATALOG-EDIT",
                    reason="Direct stock edit in Product Catalog",
                )
            )

        db.session.commit()
        flash(f'Updated "{name}".', "success")
        return redirect(url_for("products_view"))

    @app.route("/products/<int:product_id>/delete", methods=["POST"])
    @manager_required
    def delete_product(product_id):
        product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
        # Archive products that already appear on past receipts so sales history stays intact
        has_sales = SaleItem.query.filter_by(product_id=product.id).first() is not None
        if has_sales:
            product.is_active = False
        else:
            db.session.delete(product)
        db.session.commit()
        flash(f'Removed "{product.name}" from active catalog.', "success")
        return redirect(url_for("products_view"))

    @app.route("/suppliers/add", methods=["POST"])
    @manager_required
    def add_supplier():
        name = (request.form.get("name") or "").strip()
        contact_person = (request.form.get("contact_person") or "").strip()
        email = (request.form.get("email") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        address = (request.form.get("address") or "").strip()
        try:
            lead_time_days = int(request.form.get("lead_time_days", "3"))
        except ValueError:
            lead_time_days = -1

        if not name or not contact_person or "@" not in email or not phone or lead_time_days < 0:
            flash("Please complete all required supplier fields with a valid email.", "danger")
            return redirect(url_for("products_view", tab="suppliers"))

        db.session.add(
            Supplier(
                name=name,
                contact_person=contact_person,
                email=email,
                phone=phone,
                address=address,
                lead_time_days=lead_time_days,
            )
        )
        db.session.commit()
        flash(f'Supplier "{name}" added.', "success")
        return redirect(url_for("products_view", tab="suppliers"))

    @app.route("/suppliers/<int:supplier_id>/delete", methods=["POST"])
    @manager_required
    def delete_supplier(supplier_id):
        supplier = Supplier.query.get_or_404(supplier_id)
        db.session.delete(supplier)
        db.session.commit()
        flash(f'Deleted supplier "{supplier.name}".', "success")
        return redirect(url_for("products_view", tab="suppliers"))

    # --- Inventory & Movements ---
    @app.route("/inventory")
    @login_required
    def inventory_view():
        products = Product.query.filter_by(is_active=True).order_by(Product.name.asc()).all()
        alert_products = sorted(
            [p for p in products if p.stock_qty <= p.reorder_level],
            key=lambda p: p.stock_qty,
        )
        movements = (
            StockMovement.query.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
            .limit(120)
            .all()
        )
        return render_template(
            "inventory.html",
            active_page="inventory",
            products=products,
            alert_products=alert_products,
            movements=movements,
        )

    @app.route("/inventory/adjust", methods=["POST"])
    @login_required
    def adjust_inventory():
        try:
            product_id = int(request.form.get("product_id", ""))
            qty_input = int(request.form.get("quantity_change", ""))
        except ValueError:
            flash("Invalid product or quantity specified.", "danger")
            return redirect(url_for("inventory_view"))

        movement_type = (request.form.get("movement_type") or "ADJUSTMENT").strip().upper()
        reason = (request.form.get("reason") or "").strip()
        reference = (request.form.get("reference") or "").strip()

        if movement_type == "ADJUSTMENT" and g.current_user.role != "manager":
            flash("Only managers can record audit adjustments. Staff may record Restock or Returns.", "danger")
            return redirect(url_for("inventory_view"))

        if movement_type not in {"RESTOCK", "ADJUSTMENT", "RETURN"} or qty_input == 0 or not reason:
            flash("Movement type, non-zero quantity, and reason are required.", "danger")
            return redirect(url_for("inventory_view"))

        product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
        signed_delta = abs(qty_input) if movement_type in {"RESTOCK", "RETURN"} else qty_input

        if product.stock_qty + signed_delta < 0:
            flash(f"Cannot reduce stock below 0 (current stock: {product.stock_qty}).", "danger")
            return redirect(url_for("inventory_view"))

        prev_qty = product.stock_qty
        product.stock_qty = prev_qty + signed_delta
        db.session.add(
            StockMovement(
                product_id=product.id,
                movement_type=movement_type,
                quantity_change=signed_delta,
                previous_qty=prev_qty,
                new_qty=product.stock_qty,
                reference=reference or f"{movement_type}-{int(datetime.now(timezone.utc).timestamp()) % 10000}",
                reason=reason,
            )
        )
        db.session.commit()
        flash(f'Recorded {movement_type} for "{product.name}" (new stock: {product.stock_qty}).', "success")
        return redirect(url_for("inventory_view"))

    # --- Point of Sale & Receipts ---
    @app.route("/pos")
    @login_required
    def pos_view():
        products = Product.query.filter_by(is_active=True).order_by(Product.name.asc()).all()
        customers = Customer.query.order_by(Customer.name.asc()).all()
        sales = Sale.query.order_by(Sale.created_at.desc(), Sale.id.desc()).limit(50).all()
        categories = sorted({p.category for p in products})
        return render_template(
            "pos.html",
            active_page="pos",
            products=products,
            customers=customers,
            sales=sales,
            categories=categories,
        )

    @app.route("/api/pos/checkout", methods=["POST"])
    @login_required
    def pos_checkout():
        payload = request.get_json(silent=True) or {}
        items_payload = payload.get("items") or []
        payment_method = str(payload.get("payment_method") or "Card")
        customer_id_raw = payload.get("customer_id")
        points_to_redeem = int(payload.get("points_to_redeem") or 0)

        if not items_payload:
            return jsonify({"error": "Cart must contain at least one item."}), 400
        if payment_method not in {"Card", "Cash", "E-Wallet", "Bank Transfer"}:
            return jsonify({"error": "Invalid payment method."}), 400

        customer = None
        if customer_id_raw:
            customer = Customer.query.get(int(customer_id_raw))
            if not customer:
                return jsonify({"error": "Selected customer not found."}), 404

        merged_qty = {}
        for line in items_payload:
            pid = int(line.get("product_id", 0))
            qty = int(line.get("quantity", 0))
            if pid <= 0 or qty <= 0:
                return jsonify({"error": "Each cart item requires a positive quantity."}), 400
            merged_qty[pid] = merged_qty.get(pid, 0) + qty

        verified = []
        for pid, qty in merged_qty.items():
            prod = Product.query.filter_by(id=pid, is_active=True).first()
            if not prod:
                return jsonify({"error": f"Product #{pid} not found."}), 404
            if prod.stock_qty < qty:
                return jsonify({"error": f'Insufficient stock for "{prod.name}". Available: {prod.stock_qty}.'}), 400
            verified.append((prod, qty))

        totals = calculate_order_totals(
            items=[{"unit_price": p.selling_price, "quantity": q} for p, q in verified],
            points_to_redeem=points_to_redeem if customer else 0,
            customer_points=customer.loyalty_points if customer else 0,
        )

        now = datetime.now(timezone.utc)
        receipt_number = f"RCP-{now.strftime('%Y%m')}-{secrets.randbelow(9000) + 1000}"
        earned = totals["points_earned"] if customer else 0

        sale = Sale(
            receipt_number=receipt_number,
            customer_id=customer.id if customer else None,
            subtotal=totals["subtotal"],
            discount_amount=totals["discount_amount"],
            tax_amount=totals["tax_amount"],
            total_amount=totals["total_amount"],
            points_earned=earned,
            points_redeemed=totals["points_redeemed"],
            payment_method=payment_method,
            user_id=g.current_user.id,
            cashier_name=g.current_user.full_name,
            created_at=now,
        )
        db.session.add(sale)
        db.session.flush()

        for prod, qty in verified:
            line_total = round_money(prod.selling_price * qty)
            db.session.add(
                SaleItem(
                    sale_id=sale.id,
                    product_id=prod.id,
                    product_name=prod.name,
                    sku=prod.sku,
                    quantity=qty,
                    unit_price=prod.selling_price,
                    line_total=line_total,
                )
            )
            prev_qty = prod.stock_qty
            prod.stock_qty = prev_qty - qty
            db.session.add(
                StockMovement(
                    product_id=prod.id,
                    movement_type="SALE",
                    quantity_change=-qty,
                    previous_qty=prev_qty,
                    new_qty=prod.stock_qty,
                    reference=receipt_number,
                    reason=f"POS Sale ({payment_method})",
                )
            )

        if customer:
            customer.loyalty_points = max(
                0, customer.loyalty_points - totals["points_redeemed"] + earned
            )
            customer.total_spent = round_money(customer.total_spent + totals["total_amount"])
            customer.visits_count += 1

        db.session.commit()
        return jsonify(
            {
                "sale_id": sale.id,
                "receipt_url": url_for("receipt_view", sale_id=sale.id),
            }
        ), 201

    @app.route("/receipt/<int:sale_id>")
    @login_required
    def receipt_view(sale_id):
        sale = Sale.query.get_or_404(sale_id)
        return render_template("receipt.html", active_page="pos", sale=sale)

    # --- Customers & Loyalty ---
    @app.route("/customers")
    @login_required
    def customers_view():
        customers = Customer.query.order_by(Customer.total_spent.desc(), Customer.name.asc()).all()
        return render_template("customers.html", active_page="customers", customers=customers)

    @app.route("/customers/add", methods=["POST"])
    @login_required
    def add_customer():
        name = (request.form.get("name") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        email = (request.form.get("email") or "").strip()

        if not name or not phone:
            flash("Customer name and phone number are required.", "danger")
            return redirect(url_for("customers_view"))
        if Customer.query.filter_by(phone=phone).first():
            flash("A customer with this phone number already exists.", "danger")
            return redirect(url_for("customers_view"))

        db.session.add(Customer(name=name, phone=phone, email=email))
        db.session.commit()
        flash(f'Enrolled loyalty customer "{name}".', "success")
        return redirect(url_for("customers_view"))

    @app.route("/customers/<int:customer_id>/edit", methods=["POST"])
    @manager_required
    def edit_customer(customer_id):
        customer = Customer.query.get_or_404(customer_id)
        name = (request.form.get("name") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        email = (request.form.get("email") or "").strip()
        try:
            loyalty_points = int(request.form.get("loyalty_points", str(customer.loyalty_points)))
        except ValueError:
            loyalty_points = -1

        if not name or not phone or loyalty_points < 0:
            flash("Valid name, phone, and non-negative points are required.", "danger")
            return redirect(url_for("customers_view"))

        dup = Customer.query.filter(Customer.phone == phone, Customer.id != customer_id).first()
        if dup:
            flash("Another customer already uses that phone number.", "danger")
            return redirect(url_for("customers_view"))

        customer.name = name
        customer.phone = phone
        customer.email = email
        customer.loyalty_points = loyalty_points
        db.session.commit()
        flash(f'Updated customer "{name}".', "success")
        return redirect(url_for("customers_view"))

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="127.0.0.1", port=5000, debug=False)
