# Test Log — Inventory Reorder Advisor (AI-13)

**Model Used:** `openai/gpt-oss-120b` (via Groq API)  
**Sample Dataset:** `data/inventory.csv` (75 SKUs across 4 suppliers)

---

## Functional & Edge-Case Test Cases (12 Tests)

| Test ID | Test Scenario / Input | Expected Behavior | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| TC-01 | Upload valid 75-row `data/inventory.csv` | Preview first 15 rows, compute `days_of_stock_left`, flag items where `days_of_stock_left < lead_time_days`. | Preview rendered cleanly; low-stock SKUs flagged accurately. | PASS |
| TC-02 | Upload empty CSV file (0 rows) | Show clear validation error (`The uploaded CSV file is empty.`) without crashing. | Displayed red validation error cleanly. | PASS |
| TC-03 | Upload CSV missing required columns (e.g., `lead_time_days` removed) | Show clear error listing missing column names. | Displayed `Missing required columns: lead_time_days`. | PASS |
| TC-04 | Upload CSV with non-numeric text in `unit_cost` | Reject invalid numeric conversion with clear validation error. | Caught via `pd.to_numeric` and showed validation error. | PASS |
| TC-05 | Edge case: Item with zero average daily sales (`SKU1010`, `avg_daily_sales = 0.0`) | Avoid division-by-zero (`inf`), skip from reorder flag, display info notice. | Skipped safely and showed info message in UI. | PASS |
| TC-06 | Edge case: Item with negative stock (`SKU1025`, `stock_on_hand = -4`) | Isolate as data error, exclude from automated reorder math, warn manager. | Flagged in warning table for manual stock audit. | PASS |
| TC-07 | Healthy inventory CSV where all items have `days_of_stock_left >= lead_time_days` | Display success message that no items need reordering and stop before AI calls. | Displayed green success banner cleanly. | PASS |
| TC-08 | Exact number integrity check (Critical AI Rule) | Supplier email quantities, unit costs, and INR totals match `pandas` table identically. | Python injected `{{ITEM_TABLE}}` directly; numbers matched identically. | PASS |
| TC-09 | Supplier isolation check (Responsible AI) | Each supplier receives only their own flagged SKUs; zero cross-supplier leakage. | Verified via `groupby("supplier")` and assertion check; 4 separate drafts created. | PASS |
| TC-10 | JSON output structure check | Groq returns valid JSON containing exact keys `supplier`, `subject`, and `body`. | Parsed cleanly with `response_format={"type": "json_object"}`. | PASS |
| TC-11 | Missing `GROQ_API_KEY` handling | Display clear error message prompting user to set key in `.env` or `st.secrets`. | Showed clear configuration error without stack trace. | PASS |
| TC-1
