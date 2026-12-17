
import streamlit as st
from groq import Groq

client = Groq(api_key=st.secrets["GROQ_API_KEY"])

st.title("Invoice Email Extractor")

# Automatically find an active text model on your Groq account
available_models = [
    m.id for m in client.models.list().data
    if "whisper" not in m.id.lower() and "guard" not in m.id.lower()
]
selected_model = st.selectbox("Select Active Groq Model:", available_models)

email_text = st.text_area("Paste sample invoice email here:", height=200)

if st.button("Extract & Save to Log"):
    if email_text.strip():
        prompt = f"""
        Extract the Name, Company Name, and Payment/Billing Amount from the email below.
        Return ONLY a single Markdown table row in this exact format, with no extra text:
        | Name | Company Name | Payment |

        Email:
        {email_text}
        """

        response = client.chat.completions.create(
            model=selected_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )

        extracted_row = response.choices[0].message.content.strip()

        st.success("Extracted Data:")
        st.markdown(f"| Name | Company Name | Payment |\n| :--- | :--- | :--- |\n{extracted_row}")

        with open("log.md", "a", encoding="utf-8") as f:
            f.write(extracted_row + "\n")

        st.info("Saved to log.md!")
    else:
        st.warning("Please paste an email first.")


