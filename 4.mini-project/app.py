import json
import math
import os
from pathlib import Path
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

REQUIRED_COLUMNS = [
    "sku",
    "product_name",
    "supplier",
    "stock_on_hand",
    "avg_daily_sales",
    "lead_time_days",
    "unit_cost",
]


def get_groq_api_key() -> str | None:
  try:
    if "GROQ_API_KEY" in st.secrets:
      return st.secrets["GROQ_API_KEY"]
  except Exception:
    pass
  return os.getenv("GROQ_API_KEY")


def get_active_groq_model(client: Groq) -> str:
  available = [m.id for m in client.models.list().data]
  preferred = [
      "openai/gpt-oss-120b",
      "openai/gpt-oss-20b",
      "qwen/qwen3-32b",
      "llama-3.3-70b-versatile",
      "llama-3.1-8b-instant",
      "meta-llama/llama-4-scout-17b-16e-instruct",
  ]
  for candidate in preferred:
    if candidate in available:
      return candidate
  for mid in available:
    if not any(
        skip in mid.lower()
        for skip in ["whisper", "guard", "tts", "playai", "orpheus", "safeguard"]
    ):
      return mid
  raise RuntimeError(
      f"No active chat models are enabled on your Groq key. Models visible: {available}. "
      "Check console.groq.com -> Settings -> Limits -> Model Limits to enable a model."
  )


def load_prompt(filename: str) -> str:
  prompt_path = Path(__file__).resolve().parent / "prompts" / filename
  if prompt_path.exists():
    return prompt_path.read_text(encoding="utf-8")
  return ""



def validate_and_process_inventory(
    df: pd.DataFrame, target_days_cover: int = 14
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
  if df.empty:
    raise ValueError("The uploaded CSV file is empty.")

  df.columns = [c.strip().lower() for c in df.columns]
  missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
  if missing:
    raise ValueError(f"Missing required columns: {', '.join(missing)}")

  work = df.copy()
  numeric_cols = [
      "stock_on_hand",
      "avg_daily_sales",
      "lead_time_days",
      "unit_cost",
  ]
  for col in numeric_cols:
    work[col] = pd.to_numeric(work[col], errors="coerce")

  if work[numeric_cols].isna().any().any():
    raise ValueError(
        "One or more numeric columns contain invalid or missing values."
    )

  # Edge case 1: Negative stock (data error)
  data_errors = work[work["stock_on_hand"] < 0].copy()
  valid = work[work["stock_on_hand"] >= 0].copy()

  # Edge case 2: Zero or negative avg_daily_sales (avoid division by zero)
  valid["days_of_stock_left"] = valid.apply(
      lambda r: round(r["stock_on_hand"] / r["avg_daily_sales"], 1)
      if r["avg_daily_sales"] > 0
      else float("inf"),
      axis=1,
  )

  # Flag items where days_of_stock_left < lead_time_days
  valid["needs_reorder"] = (valid["avg_daily_sales"] > 0) & (
      valid["days_of_stock_left"] < valid["lead_time_days"]
  )

  # Deterministic pandas reorder math: cover lead time + target buffer days
  def calc_reorder_qty(row: pd.Series) -> int:
    if not row["needs_reorder"]:
      return 0
    desired_units = math.ceil(
        row["avg_daily_sales"] * (row["lead_time_days"] + target_days_cover)
    )
    return max(1, int(desired_units - row["stock_on_hand"]))

  valid["reorder_qty"] = valid.apply(calc_reorder_qty, axis=1)
  valid["estimated_cost_inr"] = (
      valid["reorder_qty"] * valid["unit_cost"]
  ).round(2)

  def classify_urgency(row: pd.Series) -> str:
    if not row["needs_reorder"]:
      return "OK"
    ratio = (
        row["days_of_stock_left"] / row["lead_time_days"]
        if row["lead_time_days"] > 0
        else 0
    )
    if row["stock_on_hand"] == 0 or ratio < 0.5:
      return "Critical"
    return "High"

  valid["urgency"] = valid.apply(classify_urgency, axis=1)
  flagged = valid[valid["needs_reorder"]].copy()
  return valid, flagged, data_errors


def format_exact_item_block(supplier_df: pd.DataFrame) -> str:
  lines = []
  for _, row in supplier_df.iterrows():
    lines.append(
        f"- {row['sku']} | {row['product_name']} | "
        f"Reorder Qty: {int(row['reorder_qty'])} units | "
        f"Unit Cost: INR {row['unit_cost']:,.2f} | "
        f"Line Total: INR {row['estimated_cost_inr']:,.2f}"
    )
  grand_total = supplier_df["estimated_cost_inr"].sum()
  lines.append(f"Total Estimated Order Value: INR {grand_total:,.2f}")
  return "\n".join(lines)


def generate_supplier_email(
    client: Groq, supplier: str, supplier_df: pd.DataFrame, model_name: str
) -> dict:
  system_prompt = load_prompt("supplier_email_prompt.txt")
  minimal_items = supplier_df[[
      "sku",
      "product_name",
      "urgency",
      "days_of_stock_left",
      "lead_time_days",
  ]].to_dict(orient="records")

  user_prompt = (
      f"Supplier: {supplier}\n"
      f"Urgent items metadata: {json.dumps(minimal_items)}\n"
      "Draft the purchase request JSON now."
  )

  response = client.chat.completions.create(
      model=model_name,
      messages=[
          {"role": "system", "content": system_prompt},
          {"role": "user", "content": user_prompt},
      ],
      temperature=0.2,
      response_format={"type": "json_object"},
  )
  raw_text = response.choices[0].message.content or "{}"
  parsed = json.loads(raw_text)

  exact_block = format_exact_item_block(supplier_df)
  body_template = parsed.get(
      "body", f"Hello {supplier},\n\nPlease supply:\n{{{{ITEM_TABLE}}}}"
  )
  if "{{ITEM_TABLE}}" in body_template:
    final_body = body_template.replace("{{ITEM_TABLE}}", exact_block)
  else:
    final_body = f"{body_template}\n\n{exact_block}"

  return {
      "supplier": supplier,
      "subject": parsed.get(
          "subject", f"Urgent Purchase Reorder Request - {supplier}"
      ),
      "body": final_body,
  }


def generate_priority_summary(
    client: Groq, flagged_df: pd.DataFrame, model_name: str
) -> str:
  system_prompt = load_prompt("priority_summary_prompt.txt")
  minimal_summary_rows = flagged_df[[
      "sku",
      "product_name",
      "supplier",
      "urgency",
      "days_of_stock_left",
      "lead_time_days",
      "reorder_qty",
      "estimated_cost_inr",
  ]].to_dict(orient="records")

  response = client.chat.completions.create(
      model=model_name,
      messages=[
          {"role": "system", "content": system_prompt},
          {"role": "user", "content": json.dumps(minimal_summary_rows)},
      ],
      temperature=0.2,
  )
  return (response.choices[0].message.content or "").strip()


def style_urgency(val: str) -> str:
  if val == "Critical":
    return "background-color: #ffcccc; color: #7f0000; font-weight: bold;"
  if val == "High":
    return "background-color: #ffe8cc; color: #7f3f00; font-weight: bold;"
  return ""


# --- Streamlit UI ---
st.set_page_config(page_title="Inventory Reorder Advisor", layout="wide")
st.title("Inventory Reorder Advisor")
st.caption("Upload inventory CSV to identify low-stock SKUs and draft supplier purchase requests.")

uploaded_file = st.file_uploader("Upload inventory CSV", type=["csv"])

if uploaded_file is not None:
  try:
    raw_df = pd.read_csv(uploaded_file)
    st.subheader("Uploaded Inventory Preview")
    st.dataframe(raw_df.head(15), use_container_width=True)

    processed_df, flagged_df, error_df = validate_and_process_inventory(raw_df)

    if not error_df.empty:
      st.warning(
          f"Found {len(error_df)} row(s) with negative stock (data error). "
          "These rows were excluded from automated reorder calculations and need manual audit:"
      )
      st.dataframe(error_df, use_container_width=True)

    zero_sales_count = int((processed_df["avg_daily_sales"] == 0).sum())
    if zero_sales_count > 0:
      st.info(
          f"{zero_sales_count} item(s) have zero average daily sales and were safely skipped (no division-by-zero)."
      )

    if flagged_df.empty:
      st.success("All valid inventory items have sufficient stock above lead time.")
      st.stop()

    col1, col2, col3 = st.columns(3)
    col1.metric("Items Flagged for Reorder", len(flagged_df))
    col2.metric("Suppliers Affected", flagged_df["supplier"].nunique())
    col3.metric(
        "Total Reorder Cost (INR)",
        f"INR {flagged_df['estimated_cost_inr'].sum():,.2f}",
    )

    st.subheader("Flagged Reorder Table")
    display_cols = [
        "sku",
        "product_name",
        "supplier",
        "stock_on_hand",
        "avg_daily_sales",
        "days_of_stock_left",
        "lead_time_days",
        "urgency",
        "reorder_qty",
        "unit_cost",
        "estimated_cost_inr",
    ]
    styled_table = flagged_df[display_cols].style.map(
        style_urgency, subset=["urgency"]
    )
    st.dataframe(styled_table, use_container_width=True)

    csv_bytes = flagged_df[display_cols].to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download Reorder List (CSV)",
        data=csv_bytes,
        file_name="reorder_list.csv",
        mime="text/csv",
    )

    st.divider()
    st.subheader("AI Priority Summary & Supplier Purchase Drafts")
    st.warning(
        "Responsible AI Notice: All generated emails are drafts and must be reviewed by the store manager before sending."
    )

    api_key = get_groq_api_key()
    if not api_key:
      st.error(
          "GROQ_API_KEY is missing. Add it to your .env file locally or Streamlit Secrets in deployment."
      )
      st.stop()

    if st.button("Generate AI Priority Summary & Supplier Emails", type="primary"):
      try:
        client = Groq(api_key=api_key)
        active_model = get_active_groq_model(client)
        st.caption(f"Active Groq model used: `{active_model}`")

        with st.spinner("Generating priority summary and supplier drafts..."):
          summary_text = generate_priority_summary(
              client, flagged_df, active_model
          )
          st.markdown("### Priority Summary")
          st.markdown(summary_text)

          st.markdown("### Supplier Purchase Request Drafts (JSON & Preview)")
          for supplier, group_df in flagged_df.groupby("supplier"):
            assert (group_df["supplier"] == supplier).all()
            email_json = generate_supplier_email(
                client, str(supplier), group_df, active_model
            )

            with st.expander(
                f"Supplier: {supplier} ({len(group_df)} item(s))", expanded=True
            ):
              st.markdown(f"**Subject:** {email_json['subject']}")
              st.text_area(
                  f"Draft Email Body ({supplier})",
                  value=email_json["body"],
                  height=220,
                  key=f"body_{supplier}",
              )
              st.json(email_json)

      except json.JSONDecodeError:
        st.error("The AI returned malformed JSON. Please retry.")
      except Exception as api_err:
        st.error(f"Groq API error: {api_err}")

  except ValueError as val_err:
    st.error(f"Validation Error: {val_err}")
  except Exception as err:
    st.error(f"Unexpected Error: {err}")
