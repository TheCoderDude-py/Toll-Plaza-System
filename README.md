# Automated Toll Plaza System (FASTag ETC)

A clean, simple, and elegant **Electronic Toll Collection (ETC)** simulation platform implementing the core **60% essential functional requirements** of the Software Requirements Specification (SRS):

---

## 📌 Core Features Implemented (60% Essential Scope)

1. **Vehicle Detection (SRS 3.2.1):** Reads vehicle number or FASTag ID via quick presets or manual input.
2. **Vehicle Classification (SRS 3.2.2):** Classifies vehicles into **Car/LMV (₹85)**, **Bus/Truck (₹280)**, and **Two-Wheeler (Exempt ₹0)**.
3. **Toll Calculation (SRS 3.2.3):** Real-time toll rate lookup based on category.
4. **FASTag Verification (SRS 3.2.4):** Checks active wallet balance against the required toll fee.
5. **Payment Processing (SRS 3.2.5):**
   - **Auto-Debit:** Deducts toll from FASTag balance and records transaction.
   - **Cash Fallback:** If balance is low, immediately prompts a 1-click **"Pay Cash & Open Gate"** option.
6. **Digital Receipt Generation (SRS 3.2.6):** Generates a clean digital receipt with Txn ID, Vehicle No, Category, Amount, Timestamp, and a **Print Receipt** button.
7. **Gate Signal Display (SRS 3.2.7):** Clean, prominent text-based gate status:
   - `[ 🔴 GATE CLOSED (STOP) ]` — Barrier arm down.
   - `[ 🟢 GATE OPEN (PROCEED) ]` — Toll paid; gate opens and auto-resets after 4 seconds.
8. **Transaction Audit Log (SRS 3.2.8 & 3.2.9):** Live transaction records table with live revenue and pass count KPIs.

---

## 🧹 Section Data Clearing Buttons
- **`Reset Screen`**: Clears the current scanned vehicle display, resets the gate to CLOSED, and clears the receipt.
- **`Clear Input`**: Wipes the manual vehicle number input box.
- **`Clear Receipt`**: Resets the receipt slip display.
- **`Clear History`**: Deletes all transaction records and resets the total revenue counter to ₹0.00.
- **`Reset Test Data`**: Restores all sample vehicle balances back to default.

---

## 🚀 How to Run the Software

1. Open PowerShell or Terminal:
   ```powershell
   cd C:\Users\user\.gemini\antigravity\scratch\toll-plaza-system
   ```
2. Start the application:
   ```powershell
   python app.py
   ```
   *(Or double-click `run.bat`).*
3. Open your browser:
   ```
   http://127.0.0.1:5000
   ```
