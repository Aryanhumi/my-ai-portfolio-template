
import streamlit as st
from groq import Groq

# Initialize Groq client (replace with your actual Groq API key)
client = Groq(api_key="YOUR_GROQ_API_KEY")

st.title("Invoice Email Extractor")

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
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
             )

        extracted_row = response.choices[0].message.content.strip()

        # Display result in Streamlit
        st.success("Extracted Data:")
        st.markdown(f"| Name | Company Name | Payment |\n| :--- | :--- | :--- |\n{extracted_row}")

        # Append result to log.md
        with open("log.md", "a", encoding="utf-8") as f:
            f.write(extracted_row + "\n")
        
        st.info("Saved to log.md!")
    else:
        st.warning("Please paste an email first.")
