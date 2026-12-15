document.addEventListener("DOMContentLoaded", () => {
  const cartContainer = document.getElementById("cartItemsContainer");
  if (!cartContainer) {
    return;
  }

  const cart = [];
  const completeBtn = document.getElementById("completeSaleBtn");
  const custSelect = document.getElementById("posCustomerSelect");
  const redeemBox = document.getElementById("redeemPointsBox");
  const redeemInput = document.getElementById("redeemPointsInput");
  const pointsDisplay = document.getElementById("custPointsDisplay");
  const searchInput = document.getElementById("posSearchInput");
  const categorySelect = document.getElementById("posCategorySelect");
  const errorBox = document.getElementById("posErrorAlert");

  function roundMoney(value) {
    return Math.round(value * 100) / 100;
  }

  function showEmptyCartMessage() {
    cartContainer.replaceChildren();
    const emptyBox = document.createElement("div");
    emptyBox.className = "text-center text-secondary small py-4 border rounded";
    emptyBox.textContent = "Click products on the left to add them to the order.";
    cartContainer.appendChild(emptyBox);
  }

  function renderCart() {
    const selectedOption = custSelect.selectedOptions[0];
    const availablePoints = parseInt(selectedOption?.dataset.points || "0", 10);

    if (cart.length === 0) {
      showEmptyCartMessage();
      completeBtn.disabled = true;
    } else {
      cartContainer.replaceChildren();

      cart.forEach((item, index) => {
        const row = document.createElement("div");
        row.className = "d-flex justify-content-between align-items-center py-2 border-bottom small";

        const info = document.createElement("div");
        const title = document.createElement("div");
        title.className = "fw-medium";
        title.textContent = item.name;

        const unitMeta = document.createElement("div");
        unitMeta.className = "text-secondary font-mono-num";
        unitMeta.textContent = `$${item.price.toFixed(2)} each`;
        info.append(title, unitMeta);

        const controls = document.createElement("div");
        controls.className = "d-flex align-items-center gap-1";

        const decBtn = document.createElement("button");
        decBtn.type = "button";
        decBtn.className = "btn btn-outline-secondary btn-sm py-0 px-2";
        decBtn.textContent = "-";
        decBtn.addEventListener("click", () => {
          if (item.quantity > 1) {
            item.quantity -= 1;
          } else {
            cart.splice(index, 1);
          }
          renderCart();
        });

        const qtySpan = document.createElement("span");
        qtySpan.className = "font-mono-num px-1 fw-semibold";
        qtySpan.textContent = String(item.quantity);

        const incBtn = document.createElement("button");
        incBtn.type = "button";
        incBtn.className = "btn btn-outline-secondary btn-sm py-0 px-2";
        incBtn.textContent = "+";
        incBtn.addEventListener("click", () => {
          if (item.quantity < item.stock) {
            item.quantity += 1;
            renderCart();
          }
        });

        controls.append(decBtn, qtySpan, incBtn);
        row.append(info, controls);
        cartContainer.appendChild(row);
      });

      completeBtn.disabled = false;
    }

    const subtotal = roundMoney(cart.reduce((sum, item) => sum + item.price * item.quantity, 0));
    const requestedPoints = Math.max(0, parseInt(redeemInput.value || "0", 10) || 0);
    const maxRedeemable = Math.floor(subtotal / 0.01);
    const redeemedPoints = custSelect.value
      ? Math.min(requestedPoints, availablePoints, maxRedeemable)
      : 0;

    const discount = roundMoney(redeemedPoints * 0.01);
    const taxable = Math.max(0, subtotal - discount);
    const tax = roundMoney(taxable * 0.06);
    const total = roundMoney(taxable + tax);

    document.getElementById("cartSubtotal").textContent = `$${subtotal.toFixed(2)}`;
    document.getElementById("cartTax").textContent = `$${tax.toFixed(2)}`;
    document.getElementById("cartTotal").textContent = `$${total.toFixed(2)}`;

    const discountRow = document.getElementById("cartDiscountRow");
    if (discount > 0) {
      discountRow.classList.remove("d-none");
      document.getElementById("cartDiscount").textContent = `-$${discount.toFixed(2)}`;
    } else {
      discountRow.classList.add("d-none");
    }
  }

  function filterCatalogGrid() {
    const query = searchInput.value.trim().toLowerCase();
    const category = categorySelect.value;

    document.querySelectorAll(".pos-card-wrapper").forEach((card) => {
      const matchesQuery = !query || (card.dataset.search || "").includes(query);
      const matchesCat = category === "ALL" || card.dataset.category === category;
      card.style.display = matchesQuery && matchesCat ? "" : "none";
    });
  }

  document.querySelectorAll(".pos-product-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = parseInt(btn.dataset.id, 10);
      const stock = parseInt(btn.dataset.stock, 10);
      const existing = cart.find((item) => item.id === id);

      if (existing) {
        if (existing.quantity < stock) {
          existing.quantity += 1;
        }
      } else {
        cart.push({
          id,
          name: btn.dataset.name,
          price: parseFloat(btn.dataset.price),
          stock,
          quantity: 1,
        });
      }
      renderCart();
    });
  });

  document.getElementById("clearCartBtn").addEventListener("click", () => {
    cart.length = 0;
    renderCart();
  });

  custSelect.addEventListener("change", (event) => {
    const pts = parseInt(event.target.selectedOptions[0]?.dataset.points || "0", 10);
    redeemInput.value = "0";
    if (event.target.value && pts > 0) {
      redeemBox.classList.remove("d-none");
      pointsDisplay.textContent = `${pts} pts`;
    } else {
      redeemBox.classList.add("d-none");
    }
    renderCart();
  });

  redeemInput.addEventListener("input", renderCart);
  searchInput.addEventListener("input", filterCatalogGrid);
  categorySelect.addEventListener("change", filterCatalogGrid);

  completeBtn.addEventListener("click", async () => {
    errorBox.classList.add("d-none");
    completeBtn.disabled = true;

    try {
      const response = await fetch("/api/pos/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer_id: custSelect.value || null,
          payment_method: document.getElementById("posPaymentMethod").value,
          points_to_redeem: parseInt(redeemInput.value || "0", 10) || 0,
          items: cart.map((item) => ({ product_id: item.id, quantity: item.quantity })),
        }),
      });

      const data = await response.json();
      if (!response.ok) {
        errorBox.textContent = data.error || "Checkout failed.";
        errorBox.classList.remove("d-none");
        completeBtn.disabled = cart.length === 0;
        return;
      }

      window.location.href = data.receipt_url;
    } catch (err) {
      errorBox.textContent = "Network error while completing checkout.";
      errorBox.classList.remove("d-none");
      completeBtn.disabled = cart.length === 0;
    }
  });
});
