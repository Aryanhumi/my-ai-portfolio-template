# Inventory Reorder Advisor (AI-13)

A Streamlit web application powered by **Pandas** and the **Groq API** that identifies low-stock inventory items, computes exact reorder quantities and INR costs deterministically, generates an urgency priority summary, and drafts supplier-specific purchase request emails in structured JSON.

**Live App:**
**https://app-template-44110078-4ygqlhrpuj6u7y8qyjssyf.streamlit.app/**

---

## 1. Problem & Dataset Source

* **Problem:** Store managers manually tracking spreadsheets risk stockouts when items fall below supplier delivery lead times, or risk miscalculating order quantities and emailing wrong suppliers under time pressure.
* **Dataset (`data/inventory.csv`):** Synthetic retail store dataset containing **75 SKUs** across **4 suppliers** (`Apex Wholesale Traders`, `Bharat Home & Mart Supply`, `Deccan Daily Essentials`, `Eastern Packaging & Goods`) with columns:
  * `sku`, `product_name`, `supplier`, `stock_on_hand`, `avg_daily_sales`, `lead_time_days`, `unit_cost` (INR)
  * Includes built-in edge cases: `SKU1010` (`avg_daily_sales = 0.0`) and `SKU1025` (`stock_on_hand = -4` data error).

---

## 2. AI Workflow & Prompt Engineering Design

1. **Deterministic Pandas Calculation (Zero LLM Math):**
   * Validates CSV structure and numeric types.
   * Isolates negative stock (`stock_on_hand < 0`) as data errors for manual review and skips `avg_daily_sales <= 0` safely to avoid division by zero.
   * Computes `days_of_stock_left = stock_on_hand / avg_daily_sales` and flags SKUs where `days_of_stock_left < lead_time_days`.
   * Computes `reorder_qty` (covering `lead_time_days + 14` buffer days) and `estimated_cost_inr` in Python.
2. **Prompt Engineering Techniques Applied (`prompts/`):**
   * **Role Prompting (`[ROLE]`):** Assigns the LLM a clear operational persona (*inventory operations assistant drafting a supplier purchase request email for a store manager*).
   * **Contextual Prompting (`[CONTEXT]`):** Passes only that single supplier's flagged low-stock item metadata (`sku`, `product_name`, `urgency`, `days_of_stock_left`, `lead_time_days`) rather than the entire CSV.
   * **Rule-Based Prompting (`[RULES]`):** Enforces strict guardrails—no invented or altered numbers, no cross-supplier mentions, urgency-aligned subject lines, and strict JSON output.
   * **Variable Injection (`[VARIABLES]`):** Uses the `{{ITEM_TABLE}}` placeholder token so Python injects exact `pandas`-calculated reorder quantities, unit costs, and INR totals directly into the email body.
   * **Structured Prompting (`[OUTPUT FORMAT]`):** Organizes prompts into explicit sections and enforces a deterministic JSON schema (`{"supplier", "subject", "body"}`) via `response_format={"type": "json_object"}`.
3. **Prompts Stored in `prompts/`:**
   * `prompts/supplier_email_prompt.txt`
   * `prompts/priority_summary_prompt.txt`

---

## 3. Model Name Used

* **Model:** `openai/gpt-oss-120b` (accessed via Groq Chat Completions API)

---

## 4. Test Results (Pass / Fail Summary)

Full details are recorded in [`test-log.md`](test-log.md).

* **Total Tests Run:** 12 (12 Passed, 0 Failed)
* **Key Verified Scenarios:** Valid 75-row CSV processing (PASS), empty CSV handling (PASS), missing columns error handling (PASS), zero-sales SKU `SKU1010` safe skip (PASS), negative-stock SKU `SKU1025` data error isolation (PASS), exact Python-to-email quantity/cost matching (PASS), strict supplier grouping isolation (PASS), JSON schema compliance (PASS), and CSV export download (PASS).

---

## 5. Prompt Improvement & Re-Test

* **Improvement Made:** Structured `prompts/supplier_email_prompt.txt` with explicit `[ROLE]`, `[CONTEXT]`, `[RULES]`, `[VARIABLES]`, and `[OUTPUT FORMAT]` sections, requiring supplier names and urgency levels in the JSON `subject` field and tone matching for `Critical` vs `High` items.
* **Re-Test Outcome:** Re-tested across all 4 suppliers in `data/inventory.csv`. The change made email subjects immediately scannable by urgency while preserving exact deterministic numbers via Python template injection.

---

## 6. Responsible AI Checks

* **Human-in-the-Loop Review:** Prominent UI warning reminds the store manager that all generated emails are drafts and must be reviewed before sending; no emails are auto-sent.
* **Strict Supplier Isolation:** Flagged items are grouped strictly by `supplier` in Pandas (`assert (group_df["supplier"] == supplier).all()`), ensuring no supplier ever receives another supplier's SKUs or pricing.
* **Data Privacy & Secret Safety:** Uses synthetic non-confidential store data (`data/inventory.csv`); `GROQ_API_KEY` is loaded via `st.secrets` / `.env` and never committed to GitHub (`.env.example` holds placeholder text only).
