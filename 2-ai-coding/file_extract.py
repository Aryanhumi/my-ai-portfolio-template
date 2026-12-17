
import streamlit as st
from groq import Groq

client = Groq(api_key=st.secrets["GROQ_API_KEY"])

st.title("Invoice Email Extractor")

# Filter to standard chat-capable text models
excluded_keywords = ("whisper", "guard", "orpheus", "tts", "compound", "playai")
available_models = [
    m.id for m in client.models.list().data
    if not any(k in m.id.lower() for k in excluded_keywords)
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
        try:
            response = client.chat.completions.create(
                model=selected_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0
            )
            extracted_row = response.choices[0].message.content.strip()

            with open("log.md", "a", encoding="utf-8") as f:
                f.write(extracted_row + "\n")

            st.success("Extracted and saved to session log!")
        except Exception as e:
            st.error(f"Model error ({selected_model}): {e}")
            st.info("Pick a different model from the dropdown above and click Extract again.")
    else:
        st.warning("Please paste an email first.")

# Always display the current log.md contents so you can copy all rows to GitHub
st.subheader("Current log.md Preview (Copy this to GitHub)")
try:
    with open("log.md", "r", encoding="utf-8") as f:
        log_content = f.read()
except FileNotFoundError:
    log_content = "| Name | Company Name | Payment |\n| :--- | :--- | :--- |\n"

st.markdown(log_content)
st.code(log_content, language="markdown")


