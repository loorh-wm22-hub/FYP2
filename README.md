# Meridian Retail — FYP Edition (Python Flask + SQLite + SQLAlchemy + Bootstrap)

A retail inventory, POS, and business intelligence web app structured for local development in **VS Code**:

- **Python Flask** routes and application factory (`app.py`)
- **SQLAlchemy + SQLite** database models (`models.py`, database file `retail_fyp.db` auto-created on first run)
- **Business & BI Helpers** (`helpers.py`) and sample seed data (`seed.py`)
- **Bootstrap 5 + HTML + CSS + Chart.js + JavaScript** (`templates/`, `static/css/styles.css`, `static/js/`)

## Project Structure

```text
fyp/
├── app.py
├── models.py
├── helpers.py
├── seed.py
├── test_helpers.py
├── requirements.txt
├── static/
│   ├── css/styles.css
│   └── js/
│       ├── main.js
│       ├── pos.js
│       └── dashboard.js
└── templates/
    ├── base.html
    ├── setup.html
    ├── login.html
    ├── users.html
    ├── dashboard.html
    ├── products.html
    ├── inventory.html
    ├── pos.html
    ├── receipt.html
    └── customers.html
```

## Roles & First-Run Setup

- On first launch, visit **http://127.0.0.1:5000** to create the primary **Manager** account (`/setup`).
- Managers can open **Users & Staff** (`/users`) to create **Normal Staff** or additional **Manager** accounts.
- **Manager**: Full access to BI Dashboard, User Management, Catalog & Cost/Margin edits, Stock Audit Adjustments, POS, and Customer point adjustments.
- **Normal Staff**: Opens directly on Point of Sale; BI Dashboard and User Management are blocked (`403` / redirected), catalog is view-only without cost/margin columns, and inventory allows Restock/Return movements only.
- *Upgrading from an older local run?* Delete `retail_fyp.db` before restarting `python app.py` so SQLAlchemy creates the new `users` table and cashier columns cleanly.
- UserName :"Manager1" PS:"P@ss1234" Manager role
- UserName :"Staff1" PS:"P@ss1234" staff role

## How to Run in VS Code

1. Open the `fyp` folder in **VS Code** (`File -> Open Folder...`).
2. Open the VS Code integrated terminal (`Ctrl + ~`).
3. Create and activate a Python virtual environment:

   **Windows (PowerShell / CMD):**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```

   **macOS / Linux:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

4. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

5. Run the Flask server:
   ```bash
   python app.py
   ```

6. Open **http://127.0.0.1:5000** in your browser.

## Running Unit Tests

```bash
python -m unittest test_helpers.py -v
```
