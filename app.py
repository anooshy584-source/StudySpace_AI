import os
import io
import json
import re
import subprocess
import tempfile
import textwrap
import streamlit as st
from pathlib import Path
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

if "sources" not in st.session_state:
    st.session_state.sources = {}
elif isinstance(st.session_state.sources, list):
    st.session_state.sources = {
        s.get("name", f"Source {i + 1}"): s.get("text", "")
        for i, s in enumerate(st.session_state.sources)
    }

if "messages" not in st.session_state:
    st.session_state.messages = []
if "chat" not in st.session_state:
    st.session_state.chat = []
if "saved_notes" not in st.session_state:
    st.session_state.saved_notes = []
if "flashcards" not in st.session_state:
    st.session_state.flashcards = []
if "quiz" not in st.session_state:
    st.session_state.quiz = []
if "studio_result" not in st.session_state:
    st.session_state.studio_result = ""
if "overview_script" not in st.session_state:
    st.session_state.overview_script = ""
if "audio_script" not in st.session_state:
    st.session_state.audio_script = ""
if "audio_bytes" not in st.session_state:
    st.session_state.audio_bytes = None
if "audio_data" not in st.session_state:
    st.session_state.audio_data = None
if "video_bytes" not in st.session_state:
    st.session_state.video_bytes = None
if "video_data" not in st.session_state:
    st.session_state.video_data = None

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
    return [text[i:i + size] for i in range(0, len(text), size)] or [""]


def source_context():
    parts = []
    if isinstance(st.session_state.sources, dict):
        items = list(st.session_state.sources.items())
    else:
        items = [
            (s.get("name", f"Source {i + 1}"), s.get("text", ""))
            for i, s in enumerate(st.session_state.sources)
        ]
    for i, (name, text) in enumerate(items, 1):
        parts.append(f"[S{i}] SOURCE: {name}\n{str(text)[:18000]}")
    return "\n\n".join(parts)


def ask_ai(
    prompt,
    system="You are a careful study and research assistant.",
    provider=None,
    api_key=None,
    model_name=None,
):
    provider = provider or st.session_state.get("provider", "Gemini")
    key = (api_key if api_key is not None else st.session_state.get("api_key", "")).strip()
    chosen_model = model_name or st.session_state.get("model")
    if not key:
        raise ValueError("Add your API key in the sidebar first.")

    full_prompt = (
        f"{system}\n\n"
        "Use the supplied sources as the primary evidence. If the answer is not in the sources, "
        "clearly say so. Add source references like [S1] after supported claims. Do not invent citations.\n\n"
        f"{prompt}"
    )

    if provider == "Gemini":
        from google import genai
        client = genai.Client(api_key=key)
        response = client.models.generate_content(
            model=chosen_model or "gemini-2.5-flash",
            contents=full_prompt,
        )
        return response.text or "The model returned an empty response."
    else:
        from groq import Groq
        client = Groq(api_key=key)
        completion = client.chat.completions.create(
            model=chosen_model or "llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": full_prompt},
            ],
            temperature=0.3,
        )
        return completion.choices[0].message.content


def ask_from_sources(task, provider=None, api_key=None, model_name=None):
    if not st.session_state.sources:
        raise ValueError("Upload at least one source first.")
    context = source_context()
    return ask_ai(
        f"NOTEBOOK SOURCES:\n{context}\n\nTASK:\n{task}",
        provider=provider,
        api_key=api_key,
        model_name=model_name,
    )


def make_overview_script(provider=None, api_key=None, model_name=None):
    return ask_from_sources(
        "Create a clear, engaging 2-3 minute educational audio overview of the most "
        "important ideas in these sources. Use natural spoken language, explain key "
        "terms simply, and do not add facts that are not supported by the sources. "
        "Do not include stage directions, markdown tables, or citations that would "
        "sound awkward when read aloud. Use short paragraphs.",
        provider=provider,
        api_key=api_key,
        model_name=model_name,
    )


def make_audio_bytes(script, language_code):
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
    with tempfile.TemporaryDirectory() as workdir:
        audio_path = os.path.join(workdir, "overview.mp3")
        Path(audio_path).write_bytes(audio_bytes)

        paragraphs = [p.strip() for p in re.split(r"\n+", script) if p.strip()]
        if not paragraphs:
            paragraphs = [script.strip() or "StudySpace AI Overview"]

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
            draw.text((95, 90), "STUDYSPACE AI | AUDIO OVERVIEW", fill="#c7d2fe", font=small_font)

            lines = textwrap.wrap(paragraph, width=52)
            y = 250 - (len(lines) * 18)
            for line in lines:
                draw.text((100, y), visual_text(line), fill="white", font=font)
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

            safe_last = image_paths[-1].replace("\\", "/").replace("'", "'\\''")
            concat_file.write(f"file '{safe_last}'\n")

        video_path = os.path.join(workdir, "studyspace_overview.mp4")
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        command = [
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", concat_path,
            "-i", audio_path, "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
            video_path,
        ]

        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0 or not os.path.exists(video_path):
            raise RuntimeError("Video creation failed. Please try again.")

        return Path(video_path).read_bytes()


with st.sidebar:
    st.header("⚙️ AI Settings")

    provider = st.selectbox(
        "AI Provider",
        ["Gemini", "Groq"],
    )

    if provider == "Gemini":
        api_key = st.text_input(
            "Gemini API Key",
            type="password",
        )
        model_name = "gemini-2.5-flash"
    else:
        api_key = st.text_input(
            "Groq API Key",
            type="password",
        )
        model_name = "llama-3.3-70b-versatile"

    st.session_state["provider"] = provider
    st.session_state["api_key"] = api_key
    st.session_state["model"] = model_name

    st.divider()
    st.caption("StudySpace AI — Your personal study assistant")

left_col, main_col = st.columns([1, 2])

with left_col:
    st.subheader("📂 Your Sources")

    uploaded_files = st.file_uploader(
        "Upload your study files",
        type=["pdf", "docx", "txt", "md"],
        accept_multiple_files=True,
    )

    if uploaded_files:
        for uploaded_file in uploaded_files:
            file_key = uploaded_file.name

            if file_key not in st.session_state.sources:
                try:
                    extracted_text = extract_file(uploaded_file)
                    st.session_state.sources[file_key] = extracted_text
                    st.success(f"Added: {file_key}")
                except Exception as e:
                    st.error(f"Could not read {file_key}: {e}")

    pasted_text = st.text_area(
        "Or paste your notes here",
        height=150,
        placeholder="Paste your study material...",
    )

    if st.button("➕ Add Pasted Text", use_container_width=True):
        if pasted_text.strip():
            st.session_state.sources["Pasted Notes"] = pasted_text
            st.success("Notes added!")

    if st.session_state.sources:
        st.divider()
        st.write("**Added sources:**")
        for source_name in st.session_state.sources:
            st.write(f"📄 {source_name}")

    if st.button("🗑️ Clear All Sources", use_container_width=True):
        st.session_state.sources = {}
        st.rerun()

with main_col:
    st.subheader("📚 Study Workspace")

    tab_chat, tab_studio, tab_audio = st.tabs([
        "💬 Chat",
        "✨ Studio",
        "🎧 Audio & Video",
    ])

    with tab_chat:
        st.subheader("Chat with your Sources")

        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        user_question = st.chat_input(
            "Ask anything about your uploaded material..."
        )

        if user_question:
            st.session_state.messages.append({
                "role": "user",
                "content": user_question,
            })

            with st.chat_message("user"):
                st.markdown(user_question)

            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    answer = ask_from_sources(
                        user_question,
                        provider,
                        api_key,
                        model_name,
                    )
                    st.markdown(answer)

            st.session_state.messages.append({
                "role": "assistant",
                "content": answer,
            })

    with tab_studio:
        st.subheader("✨ Study Tools")

        if not st.session_state.sources:
            st.info("Upload a file or paste notes first to use Studio.")
        else:
            studio_choice = st.selectbox(
                "Choose what you want to create",
                [
                    "Summary",
                    "Study Guide",
                    "Flashcards",
                    "MCQ Quiz",
                    "Mind Map Outline",
                    "Research Report",
                    "Audio Overview Script",
                ],
            )

            if st.button("Generate", use_container_width=True):
                prompt = (
                    f"Using the provided study material, create a {studio_choice}. "
                    "Keep it clear, organized, and useful for a student. "
                    "Do not add information that is not supported by the material."
                )

                with st.spinner(f"Creating your {studio_choice}..."):
                    result = ask_ai(
                        prompt,
                        system=source_context(),
                        provider=provider,
                        api_key=api_key,
                        model_name=model_name,
                    )

                st.session_state.studio_result = result

            if st.session_state.studio_result:
                st.markdown(st.session_state.studio_result)

                st.download_button(
                    "⬇️ Download Result",
                    data=st.session_state.studio_result,
                    file_name="studyspace_output.txt",
                    mime="text/plain",
                    use_container_width=True,
                )

    with tab_audio:
        st.subheader("🎧 Audio Overview")

        st.write(
            "Turn your study material into an audio explanation "
            "that you can listen to."
        )

        audio_language = st.selectbox(
            "Choose audio language",
            ["English", "Urdu"],
            key="audio_language",
        )

        language_code = (
            "ur" if audio_language == "Urdu" else "en"
        )

        if st.button(
            "🎙️ Generate Audio Overview",
            use_container_width=True,
        ):
            if not st.session_state.sources:
                st.warning("Please upload a file or paste notes first.")
            else:
                with st.spinner("Preparing your audio overview..."):
                    script = make_overview_script(
                        provider,
                        api_key,
                        model_name,
                    )

                    if script:
                        st.session_state.audio_script = script

                        try:
                            audio_data = make_audio_bytes(
                                script,
                                language_code,
                            )
                            st.session_state.audio_data = audio_data
                            st.success("Your audio overview is ready!")
                        except Exception as e:
                            st.error(f"Audio generation failed: {e}")

        if st.session_state.audio_data:
            st.markdown("### 🔊 Listen to your Audio Overview")

            st.audio(
                st.session_state.audio_data,
                format="audio/mp3",
            )

            st.download_button(
                "⬇️ Download Audio (MP3)",
                data=st.session_state.audio_data,
                file_name="studyspace_audio.mp3",
                mime="audio/mpeg",
                use_container_width=True,
            )

        if st.session_state.audio_script:
            with st.expander("View Audio Script"):
                st.write(st.session_state.audio_script)

        st.divider()

        st.subheader("🎬 Video Overview")

        st.write(
            "Create a simple narrated slide video from your study mater..."
        )

        if st.button(
            "Generate Video Overview",
            use_container_width=True,
        ):
            if not st.session_state.sources:
                st.warning("Please upload a file or paste notes first.")
            else:
                with st.spinner("Creating your video overview..."):
                    script = make_overview_script(
                        provider,
                        api_key,
                        model_name,
                    )

                    if script:
                        try:
                            audio_data = make_audio_bytes(
                                script,
                                language_code,
                            )

                            video_data = create_video_bytes(
                                script,
                                audio_data,
                            )

                            st.session_state.video_data = video_data
                            st.success("Your video overview is ready!")

                        except Exception as e:
                            st.error(f"Video generation failed: {e}")

        if st.session_state.video_data:
            st.markdown("### 🎥 Your Video Overview")

            st.video(st.session_state.video_data)

            st.download_button(
                "⬇️ Download Video (MP4)",
                data=st.session_state.video_data,
                file_name="studyspace_video.mp4",
                mime="video/mp4",
                use_container_width=True,
            )

st.divider()

st.subheader("📝 Saved Notes")

saved_note = st.text_area(
    "Write or save your study notes",
    height=150,
    placeholder="Write your important points here...",
)

if st.button("💾 Save Note", use_container_width=True):
    if saved_note.strip():
        st.session_state.saved_notes.append(saved_note)
        st.success("Note saved!")

if st.session_state.saved_notes:
    st.markdown("### Your Saved Notes")

    for index, note in enumerate(
        st.session_state.saved_notes,
        start=1,
    ):
        with st.expander(f"Note {index}"):
            st.write(note)

            st.download_button(
                "Download this note",
                data=note,
                file_name=f"studyspace_note_{index}.txt",
                mime="text/plain",
                key=f"download_note_{index}",
            )

st.divider()

st.caption(
    "StudySpace AI | Learn smarter, study better. 📚"
)
