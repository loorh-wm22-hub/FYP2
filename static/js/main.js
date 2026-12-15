document.addEventListener("DOMContentLoaded", () => {
  // Live table filtering on Products & Suppliers page
  const productSearch = document.getElementById("productSearch");
  if (productSearch) {
    productSearch.addEventListener("input", (event) => {
      const query = event.target.value.trim().toLowerCase();
      document.querySelectorAll("#productsTable tbody tr").forEach((row) => {
        const text = (row.textContent || "").toLowerCase();
        row.style.display = text.includes(query) ? "" : "none";
      });
    });
  }

  // Prefill Stock Adjustment modal from low-stock alert or ledger rows
  const adjustButtons = document.querySelectorAll(".adjust-trigger");
  if (adjustButtons.length > 0) {
    adjustButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const type = btn.dataset.defaultType || "RESTOCK";
        document.getElementById("adjProductId").value = btn.dataset.productId || "";
        document.getElementById("adjProductName").textContent = btn.dataset.productName || "";
        document.getElementById("adjCurrentStock").textContent = btn.dataset.productStock || "0";
        document.getElementById("adjMovementType").value = type;
        document.getElementById("adjQtyInput").value = type === "RESTOCK" ? "15" : "1";
        document.getElementById("adjReasonInput").value =
          type === "RESTOCK" ? "Supplier replenishment delivery" : "Physical inventory audit";
      });
    });
  }

  // Print receipt button
  const printBtn = document.getElementById("printReceiptBtn");
  if (printBtn) {
    printBtn.addEventListener("click", () => window.print());
  }
});
