import os
import io
import json
import re
import subprocess
import tempfile
import textwrap
import streamlit as st
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg
from mutagen.mp3 import MP3
import arabic_reshaper
from bidi.algorithm import get_display
from pypdf import PdfReader
from docx import Document

st.set_page_config(page_title="StudySpace AI", page_icon="📚", layout="wide")

st.markdown("""
<style>
.stApp {background: #f7f8fc;}
.block-container {padding-top: 1.5rem; max-width: 1400px;}
.hero {padding: 1.25rem 1.5rem; border-radius: 18px; background: linear-gradient(120deg,#172554,#4338ca); color:white; margin-bottom:1rem;}
.hero h1 {color:white; margin:0;}
.hero p {color:#e0e7ff; margin:.35rem 0 0 0;}
.panel {background:white; border:1px solid #e5e7eb; border-radius:14px; padding:1rem;}
.smallmuted {color:#64748b; font-size:.9rem;}
</style>
""", unsafe_allow_html=True)

if "sources" not in st.session_state: st.session_state.sources = []
if "chat" not in st.session_state: st.session_state.chat = []
if "saved_notes" not in st.session_state: st.session_state.saved_notes = []
if "flashcards" not in st.session_state: st.session_state.flashcards = []
if "quiz" not in st.session_state: st.session_state.quiz = []
if "overview_script" not in st.session_state: st.session_state.overview_script = ""
if "audio_bytes" not in st.session_state: st.session_state.audio_bytes = None
if "video_bytes" not in st.session_state: st.session_state.video_bytes = None

st.markdown("""
<div class="hero">
  <h1>📚 StudySpace AI</h1>
  <p>Your personal research notebook — upload sources, ask questions, and turn information into study materials.</p>
</div>
""", unsafe_allow_html=True)

def extract_file(upload):
    name = upload.name
    data = upload.getvalue()
    ext = name.lower().rsplit(".", 1)[-1]
    if ext == "pdf":
        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if ext == "docx":
        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)
    if ext in ("txt", "md"):
        return data.decode("utf-8", errors="ignore")
    raise ValueError("Unsupported file type")

def make_chunks(text, size=6500):
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return [text[i:i+size] for i in range(0, len(text), size)] or [""]

def source_context():
    parts = []
    for i, src in enumerate(st.session_state.sources, 1):
        parts.append(f"[S{i}] SOURCE: {src['name']}\n{src['text'][:18000]}")
    return "\n\n".join(parts)

def ask_ai(prompt, system="You are a careful study and research assistant."):
    provider = st.session_state.get("provider", "Gemini")
    key = st.session_state.get("api_key", "").strip()
    if not key:
        raise ValueError("Add your API key in the sidebar first.")
    full_prompt = f"{system}\n\nUse the supplied sources as the primary evidence. If the answer is not in the sources, clearly say so. Add source references like [S1] after supported claims. Do not invent citations.\n\n{prompt}"
    if provider == "Gemini":
        from google import genai
        client = genai.Client(api_key=key)
        response = client.models.generate_content(
            model=st.session_state.get("model", "gemini-2.5-flash"),
            contents=full_prompt
        )
        return response.text or "The model returned an empty response."
    else:
        from groq import Groq
        client = Groq(api_key=key)
        completion = client.chat.completions.create(
            model=st.session_state.get("model", "llama-3.3-70b-versatile"),
            messages=[
                {"role":"system","content":system},
                {"role":"user","content":full_prompt}
            ],
            temperature=0.3
        )
        return completion.choices[0].message.content

def ask_from_sources(task):
    if not st.session_state.sources:
        raise ValueError("Upload at least one source first.")
    context = source_context()
    return ask_ai(f"NOTEBOOK SOURCES:\n{context}\n\nTASK:\n{task}")


def make_overview_script():
    """Create a source-grounded narration script."""
    return ask_from_sources(
        "Create a clear, engaging 2-3 minute educational audio overview of the most "
        "important ideas in these sources. Use natural spoken language, explain key "
        "terms simply, and do not add facts that are not supported by the sources. "
        "Do not include stage directions, markdown tables, or citations that would "
        "sound awkward when read aloud. Use short paragraphs."
    )


def make_audio_bytes(script, language_code):
    """Convert narration text to an MP3 using gTTS."""
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as temp_audio:
        audio_path = temp_audio.name
    try:
        gTTS(text=script, lang=language_code, slow=False).save(audio_path)
        return Path(audio_path).read_bytes()
    finally:
        try:
            os.remove(audio_path)
        except OSError:
            pass


def create_video_bytes(script, audio_bytes):
    """Create a simple narrated slide video from the generated overview."""
    with tempfile.TemporaryDirectory() as workdir:
        audio_path = os.path.join(workdir, "overview.mp3")
        Path(audio_path).write_bytes(audio_bytes)

        paragraphs = [p.strip() for p in re.split(r"\n+", script) if p.strip()]
        if not paragraphs:
            paragraphs = [script.strip() or "StudySpace AI Overview"]

        # Keep the video readable by limiting the number of slides.
        slides = []
        for paragraph in paragraphs:
            words = paragraph.split()
            for start in range(0, len(words), 42):
                slides.append(" ".join(words[start:start + 42]))
        slides = slides[:12] or ["StudySpace AI Overview"]

        try:
            font = ImageFont.truetype("DejaVuSans.ttf", 30)
            small_font = ImageFont.truetype("DejaVuSans.ttf", 22)
        except OSError:
            font = ImageFont.load_default()
            small_font = font

        def visual_text(value):
            try:
                return get_display(arabic_reshaper.reshape(value))
            except Exception:
                return value

        image_paths = []
        for index, paragraph in enumerate(slides, start=1):
            image = Image.new("RGB", (1280, 720), "#172554")
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((55, 55, 1225, 665), radius=28, fill="#253b80")
            draw.text((95, 90), "STUDYSPACE AI  |  AUDIO OVERVIEW", fill="#c7d2fe", font=small_font)

            lines = textwrap.wrap(paragraph, width=52)
            y = 250 - (len(lines) * 18)
            for line in lines:
                draw.text((100, y), visual_text(line), fill="white", font=font, stroke_width=0)
                y += 42

            draw.text((100, 610), f"Slide {index} of {len(slides)}", fill="#c7d2fe", font=small_font)
            image_path = os.path.join(workdir, f"slide_{index:02d}.png")
            image.save(image_path)
            image_paths.append(image_path)

        audio_duration = max(MP3(audio_path).info.length, 1.0)
        slide_duration = audio_duration / len(image_paths)

        concat_path = os.path.join(workdir, "slides.txt")
        with open(concat_path, "w", encoding="utf-8") as concat_file:
            for image_path in image_paths:
                safe_path = image_path.replace("\\", "/").replace("'", "'\\''")
                concat_file.write(f"file '{safe_path}'\n")
                concat_file.write(f"duration {slide_duration:.3f}\n")
            # The concat demuxer needs the final frame repeated.
            safe_last = image_paths[-1].replace("\\", "/").replace("'", "'\\''")
            concat_file.write(f"file '{safe_last}'\n")

        video_path = os.path.join(workdir, "studyspace_overview.mp4")
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        command = [
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", concat_path,
            "-i", audio_path, "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
            video_path
        ]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0 or not os.path.exists(video_path):
            raise RuntimeError("Video creation failed. Please try again.")
        return Path(video_path).read_bytes()


with st.sidebar:
    st.header("⚙️ AI settings")
    provider = st.selectbox("AI provider", ["Gemini", "Groq"], key="provider")
    default_model = "gemini-2.5-flash" if provider == "Gemini" else "llama-3.3-70b-versatile"
    st.text_input("Model", value=default_model, key="model")
    st.text_input("API key", type="password", key="api_key", help="Your key is used by this app session. Do not share it.")
    st.caption("For deployment, use Streamlit Secrets instead of entering keys in public code.")
    st.divider()
    st.subheader("Notebook")
    st.write(f"**{len(st.session_state.sources)}** source(s) added")
    if st.button("Clear notebook", use_container_width=True):
        st.session_state.sources = []
        st.session_state.chat = []
        st.session_state.saved_notes = []
        st.session_state.flashcards = []
        st.session_state.quiz = []
        st.session_state.overview_script = ""
        st.session_state.audio_bytes = None
        st.session_state.video_bytes = None
        st.rerun()

left, main, right = st.columns([1.05, 2.2, 1.25], gap="large")

with left:
    st.subheader("📎 Sources")
    uploads = st.file_uploader("Add documents", type=["pdf","docx","txt","md"], accept_multiple_files=True)
    if st.button("Add uploaded files", use_container_width=True):
        if not uploads:
            st.info("Choose one or more files first.")
        else:
            existing = {s["name"] for s in st.session_state.sources}
            added = 0
            for file in uploads:
                if file.name in existing: continue
                try:
                    content = extract_file(file)
                    if content.strip():
                        st.session_state.sources.append({"name":file.name, "text":content})
                        added += 1
                except Exception as e:
                    st.error(f"{file.name}: {e}")
            st.success(f"Added {added} source(s).")
            st.rerun()

    with st.expander("Add pasted text"):
        pasted_name = st.text_input("Source name", value="My notes")
        pasted_text = st.text_area("Paste notes or reading material", height=130)
        if st.button("Save pasted source"):
            if pasted_text.strip():
                st.session_state.sources.append({"name":pasted_name, "text":pasted_text})
                st.success("Text source added.")
                st.rerun()

    if st.session_state.sources:
        for i, src in enumerate(st.session_state.sources):
            with st.expander(f"📄 {src['name']}"):
                st.caption(f"{len(src['text']):,} characters")
                st.write(src["text"][:900] + ("…" if len(src["text"]) > 900 else ""))
                if st.button("Remove", key=f"remove_{i}"):
                    st.session_state.sources.pop(i)
                    st.rerun()
    else:
        st.caption("Your uploaded sources will appear here.")

with main:
    tab_chat, tab_studio, tab_media, tab_notes = st.tabs(["💬 Chat", "✨ Studio", "🎧 Audio & Video", "📝 Saved notes"])

    with tab_chat:
        st.subheader("Ask your sources")
        st.caption("Answers are instructed to use your uploaded material and cite it as [S1], [S2], etc.")
        for msg in st.session_state.chat:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
        question = st.chat_input("Ask a question about your sources…", disabled=not bool(st.session_state.sources))
        if question:
            st.session_state.chat.append({"role":"user","content":question})
            with st.chat_message("user"): st.markdown(question)
            with st.chat_message("assistant"):
                with st.spinner("Reading your sources…"):
                    try:
                        history = "\n".join(f"{m['role']}: {m['content']}" for m in st.session_state.chat[-8:])
                        answer = ask_from_sources(f"Recent conversation:\n{history}\n\nAnswer the latest user question: {question}")
                        st.markdown(answer)
                        st.session_state.chat.append({"role":"assistant","content":answer})
                        if st.button("Save this answer as a note", key=f"save_{len(st.session_state.chat)}"):
                            st.session_state.saved_notes.append({"title":question[:70], "body":answer})
                            st.success("Saved to notes.")
                    except Exception as e:
                        st.error(str(e))
        if not st.session_state.sources:
            st.info("Add a PDF, Word document, text file, Markdown file, or pasted notes to begin.")

    with tab_studio:
        st.subheader("Create study materials")
        st.caption("Every generated item is based on the notebook sources.")
        choice = st.selectbox("Choose a tool", [
            "Quick summary", "Study guide", "Flashcards", "Quiz (MCQs)",
            "Mind map outline", "Research report", "Audio overview script"
        ])
        extra = st.text_input("Optional topic or instructions", placeholder="e.g. Focus on Chapter 2; beginner-friendly")
        if st.button("Generate", type="primary", use_container_width=True):
            prompts = {
                "Quick summary": "Create a clear summary with key ideas, important terms, and a short takeaway.",
                "Study guide": "Create an exam-ready study guide with headings, definitions, key points, and review questions.",
                "Flashcards": "Create 10 flashcards. Return valid JSON only as an array of objects with 'question' and 'answer' fields.",
                "Quiz (MCQs)": "Create 8 multiple-choice questions. Return valid JSON only as an array with 'question', 'options' (four strings), 'answer' (exact option text), and 'explanation'.",
                "Mind map outline": "Create a hierarchical mind-map outline using a central topic, main branches, and sub-branches. Use indented bullets.",
                "Research report": "Write a structured research report with title, introduction, themed sections, conclusion, and source references.",
                "Audio overview script": "Write a lively 3-5 minute podcast-style script for two presenters explaining the most important ideas. This creates a script, not an audio recording."
            }
            with st.spinner("Creating your material…"):
                try:
                    result = ask_from_sources(prompts[choice] + (f"\nAdditional instructions: {extra}" if extra else ""))
                    if choice == "Flashcards":
                        try:
                            cleaned = re.sub(r"^```(?:json)?|```$", "", result.strip(), flags=re.M).strip()
                            st.session_state.flashcards = json.loads(cleaned)
                            st.success("Flashcards created. Use the review controls below.")
                        except Exception:
                            st.warning("The AI response was not valid flashcard JSON. Showing the raw result.")
                            st.markdown(result)
                    elif choice == "Quiz (MCQs)":
                        try:
                            cleaned = re.sub(r"^```(?:json)?|```$", "", result.strip(), flags=re.M).strip()
                            st.session_state.quiz = json.loads(cleaned)
                            st.success("Quiz created. Answer the questions below.")
                        except Exception:
                            st.warning("The AI response was not valid quiz JSON. Showing the raw result.")
                            st.markdown(result)
                    else:
                        st.session_state.last_output = {"title":choice, "body":result}
                        st.markdown(result)
                        if st.button("Save generated material", key="save_generated"):
                            st.session_state.saved_notes.append({"title":choice, "body":result})
                            st.success("Saved to notes.")
                except Exception as e:
                    st.error(str(e))

        if st.session_state.flashcards:
            st.divider()
            st.markdown("#### 🗂️ Flashcard practice")
            if "card_index" not in st.session_state: st.session_state.card_index = 0
            cards = st.session_state.flashcards
            st.session_state.card_index = min(st.session_state.card_index, len(cards)-1)
            card = cards[st.session_state.card_index]
            st.caption(f"Card {st.session_state.card_index+1} of {len(cards)}")
            st.markdown(f"**Question:** {card.get('question','')}")
            with st.expander("Reveal answer"): st.write(card.get("answer",""))
            c1,c2 = st.columns(2)
            if c1.button("← Previous", disabled=st.session_state.card_index==0):
                st.session_state.card_index -= 1; st.rerun()
            if c2.button("Next →", disabled=st.session_state.card_index>=len(cards)-1):
                st.session_state.card_index += 1; st.rerun()

        if st.session_state.quiz:
            st.divider()
            st.markdown("#### 🧠 Test yourself")
            for i, q in enumerate(st.session_state.quiz):
                st.markdown(f"**Q{i+1}. {q.get('question','')}**")
                selected = st.radio("Choose an answer", q.get("options", []), key=f"quiz_{i}", label_visibility="collapsed")
                if st.button("Check answer", key=f"check_{i}"):
                    if selected == q.get("answer"):
                        st.success("Correct!")
                    else:
                        st.info(f"Correct answer: {q.get('answer')}")
                    st.caption(q.get("explanation",""))


    with tab_media:
        st.subheader("🎧 Audio & Video Overview")
        st.caption("Create a spoken overview and a narrated slide video from your uploaded sources.")

        language_choice = st.selectbox(
            "Narration language",
            ["English", "Urdu"],
            key="overview_language"
        )
        language_code = "en" if language_choice == "English" else "ur"

        if not st.session_state.sources:
            st.info("Upload at least one source first to create an overview.")
        else:
            if st.button("Generate Audio Overview", type="primary", use_container_width=True):
                try:
                    with st.spinner("Preparing your source-based narration..."):
                        script = make_overview_script()
                        st.session_state.overview_script = script
                    with st.spinner("Creating audio..."):
                        st.session_state.audio_bytes = make_audio_bytes(script, language_code)
                    st.success("Audio overview is ready!")
                except Exception as e:
                    st.error(f"Could not create audio: {e}")

            if st.session_state.audio_bytes:
                st.audio(st.session_state.audio_bytes, format="audio/mp3")
                st.download_button(
                    "⬇️ Download Audio (MP3)",
                    data=st.session_state.audio_bytes,
                    file_name="studyspace_audio_overview.mp3",
                    mime="audio/mpeg",
                    use_container_width=True
                )

            if st.button("Generate Video Overview", use_container_width=True):
                try:
                    with st.spinner("Preparing narration and sl
