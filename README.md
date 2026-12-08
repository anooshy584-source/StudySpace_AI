# StudySpace AI — NotebookLM-inspired study assistant

A Streamlit MVP inspired by the source-grounded workflow of Google NotebookLM. It is an independent project and is not affiliated with Google.

## Included
- Upload PDF, DOCX, TXT and Markdown sources
- Add pasted notes
- Ask questions grounded in uploaded source text
- Source labels such as [S1] and [S2] in AI responses
- Generate summaries, study guides, mind-map outlines, research reports and audio-overview scripts
- Generate interactive flashcards and multiple-choice quizzes
- Save chat answers and generated materials as notes
- Choose Gemini or Groq as the model provider

## 1. Install Python
Use Python 3.10 or newer.

## 2. Create a virtual environment (recommended)
```bash
python -m venv .venv
```
Windows:
```bash
.venv\Scripts\activate
```
macOS/Linux:
```bash
source .venv/bin/activate
```

## 3. Install packages
```bash
pip install -r requirements.txt
```

## 4. Run
```bash
streamlit run app.py
```

## 5. Add an API key
In the app sidebar:
- Select Gemini and enter a Gemini API key, or
- Select Groq and enter a Groq API key.

The default model is `gemini-2.5-flash` for Gemini and `llama-3.3-70b-versatile` for Groq. Change the model field if your account uses a different available model.

## Deploy on Streamlit Community Cloud
1. Create a GitHub repository.
2. Upload `app.py`, `requirements.txt`, and `README.md`.
3. In Streamlit Community Cloud, connect the repository and choose `app.py` as the main file.
4. Add your API key under the app's **Secrets** settings. For example:
```toml
GEMINI_API_KEY = "your-key"
```
For this MVP, the sidebar key field is used. Do not commit real API keys to GitHub. For a production deployment, modify the app to read the key from `st.secrets` and avoid accepting shared/public credentials in the UI.

## Important limitations
- This is an MVP, not a full NotebookLM clone.
- Source citations are source-level labels, not exact page/paragraph citations. Always verify important claims against the original files.
- Large files are truncated per source before being sent to the model; very large collections may exceed model context limits.
- Web URL ingestion, YouTube transcript extraction, Google Drive import, user accounts, cloud persistence and collaboration are not included.
- "Audio overview" currently generates a two-host script; it does not synthesize audio. Video overview and slide-deck export are future enhancements.
- Uploaded file text is held in Streamlit session memory and is not stored in a database by this starter app.
- Avoid uploading confidential or sensitive documents to an AI service unless you understand that provider's data handling terms.

## Suggested project explanation for a demo
"StudySpace AI is a source-grounded AI notebook. The user uploads learning material, and the application extracts text from the files. The selected LLM receives the source text together with the user's request. It can answer questions, generate study resources, and provide source labels so users can check the original material."
