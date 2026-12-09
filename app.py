import streamlit as st
import asyncio
import edge_tts
import tempfile
import os
import json
import re
import time

from google import genai
from google.genai import types


# ==========================================
# 1. APPLICATION SETTINGS
# ==========================================

st.set_page_config(
    page_title="Urdu Persian AI Translator",
    page_icon="🌍",
    layout="centered"
)

# Select a Gemini model available to your account.
# Change this value if it is not available in AI Studio.
GEMINI_MODEL = "gemini-3.5-flash-lite"


# ==========================================
# 2. APPLICATION DESIGN
# ==========================================

st.markdown("""
<style>

.main {
    background-color: #f8fafc;
}

h1 {
    text-align: center;
    color: #17365D;
}

.subtitle {
    text-align: center;
    color: gray;
}

textarea {
    direction: rtl !important;
    text-align: right !important;
    font-size: 18px !important;
}

</style>
""", unsafe_allow_html=True)


st.title("🌍 Urdu ↔ Persian Translator")

st.markdown(
    '<p class="subtitle">AI Powered Voice Translation</p>',
    unsafe_allow_html=True
)

st.divider()


# ==========================================
# 3. SECURE API KEY
# ==========================================

def get_api_key():

    try:
        key = st.secrets.get("GEMINI_API_KEY", "")

        if key:
            return key

    except Exception:
        pass

    return os.getenv("GEMINI_API_KEY", "")


API_KEY = get_api_key()

if not API_KEY:

    st.error(
        "Gemini API key not found. "
        "Please add GEMINI_API_KEY in Streamlit Secrets."
    )

    st.stop()


# ==========================================
# 4. CONNECT TO GEMINI
# ==========================================

client = genai.Client(api_key=API_KEY)


# ==========================================
# 5. LANGUAGE AND VOICE SETTINGS
# ==========================================

VOICES = {

    "Urdu": {
        "Female": "ur-PK-UzmaNeural",
        "Male": "ur-PK-AsadNeural"
    },

    "Persian": {
        "Female": "fa-IR-DilaraNeural",
        "Male": "fa-IR-FaridNeural"
    }

}


# ==========================================
# 6. GEMINI AUDIO PROCESSING
# ==========================================

def process_audio(audio_bytes, mime_type, source_choice):

    if source_choice == "Automatic Detection":

        language_instruction = """
        Automatically detect whether the speaker is speaking
        Urdu or Persian.
        """

    else:

        language_instruction = f"""
        The speaker is expected to speak {source_choice}.
        Transcribe the speech in that language.
        """

    prompt = f"""
    You are an expert Urdu and Persian speech recognition
    and translation assistant.

    Listen carefully to the attached audio.

    {language_instruction}

    Your tasks:

    1. Identify the spoken language.
    2. Transcribe the original speech accurately.
    3. Translate the transcription into the other language.
    4. Preserve the original meaning and context.
    5. Use standard Urdu when translating into Urdu.
    6. Use standard Iranian Persian when translating into Persian.
    7. Preserve names and numbers.
    8. Do not invent words if the audio is unclear.
    9. Return the translated text in its native script.
    10. VERY IMPORTANT: Write Urdu ONLY in Urdu script (Nastaliq/Arabic letters like اردو).
    11. NEVER use Hindi or Devanagari letters (like हिंदी) anywhere in your answer.
    12. Write Persian ONLY in Persian script.

    Return ONLY valid JSON in this format:

    {{
        "detected_language": "Urdu or Persian",
        "original_text": "Original transcription",
        "translated_text": "Translated text"
    }}

    The source language must be Urdu or Persian.
    """

    audio_part = types.Part.from_bytes(
        data=audio_bytes,
        mime_type=mime_type
    )

    # Try up to 4 times if Google is busy (503 error).
    response = None

    for attempt in range(4):
        try:
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=[prompt, audio_part],
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    response_mime_type="application/json"
                )
            )
            break
        except Exception as e:
            if attempt == 3 or "503" not in str(e):
                raise
            time.sleep(3)

    response_text = response.text

    if not response_text:
        raise ValueError("Gemini returned an empty response.")

    # Extract JSON if the model includes extra formatting.
    match = re.search(
        r"\{.*\}",
        response_text,
        re.DOTALL
    )

    if not match:
        raise ValueError("Could not read Gemini's response.")

    result = json.loads(match.group())

    language = result.get("detected_language", "").strip()
    original = result.get("original_text", "").strip()
    translated = result.get("translated_text", "").strip()

    # Normalize language names.
    language_lower = language.lower()

    if language_lower in ["urdu", "ur"]:
        language = "Urdu"

    elif language_lower in ["persian", "farsi", "fa"]:
        language = "Persian"

    else:
        raise ValueError(
            "The spoken language was not identified as Urdu or Persian."
        )

    if not original or not translated:
        raise ValueError("Transcription or translation is empty.")

    return language, original, translated


# ==========================================
# 7. TEXT TO SPEECH
# ==========================================

async def generate_audio(text, voice, output_path):

    speaker = edge_tts.Communicate(
        text=text,
        voice=voice
    )

    await speaker.save(output_path)


def create_speech(text, language, gender):

    voice = VOICES[language][gender]

    temp_file = tempfile.NamedTemporaryFile(
        suffix=".mp3",
        delete=False
    )

    path = temp_file.name
    temp_file.close()

    try:

        asyncio.run(
            generate_audio(
                text,
                voice,
                path
            )
        )

        with open(path, "rb") as file:
            audio = file.read()

        return audio

    finally:

        if os.path.exists(path):
            os.remove(path)


# ==========================================
# 8. USER INTERFACE
# ==========================================

st.subheader("🎙️ Voice Input")

st.write(
    "Speak in Urdu or Persian. "
    "The application will identify the language "
    "and translate your speech."
)

source_choice = st.selectbox(

    "Spoken language",

    [
        "Automatic Detection",
        "Urdu",
        "Persian"
    ]

)

gender = st.selectbox(

    "Translated voice",

    [
        "Female",
        "Male"
    ]

)

audio_input = st.audio_input(
    "Click here to record your voice"
)


# ==========================================
# 9. TRANSLATION PROCESS
# ==========================================

if st.button(
    "🌍 Translate Voice",
    type="primary",
    use_container_width=True
):

    if audio_input is None:

        st.warning("Please record your voice first.")

    else:

        try:

            audio_bytes = audio_input.getvalue()

            if not audio_bytes:

                st.error("The recording is empty.")

                st.stop()

            if len(audio_bytes) > 15 * 1024 * 1024:

                st.error(
                    "Recording is too large. "
                    "Please record a shorter audio clip."
                )

                st.stop()

            # STEP 1: AUDIO RECOGNITION AND TRANSLATION

            with st.spinner(
                "🎧 Gemini is listening and translating..."
            ):

                detected, original, translated = process_audio(

                    audio_bytes,

                    audio_input.type or "audio/wav",

                    source_choice

                )

            target = (
                "Persian"
                if detected == "Urdu"
                else "Urdu"
            )

            # STEP 2: DISPLAY RESULTS

            st.success(
                f"Detected language: {detected}"
            )

            st.divider()

            st.subheader(
                f"📝 Original Speech - {detected}"
            )

            st.text_area(
                "Original transcription",
                value=original,
                height=120,
                disabled=True,
                key="original_text"
            )

            st.subheader(
                f"🌐 Translation - {target}"
            )

            st.text_area(
                "Translated text",
                value=translated,
                height=150,
                disabled=True,
                key="translated_text"
            )

            # STEP 3: GENERATE TRANSLATED SPEECH

            with st.spinner(
                "🔊 Generating translated voice..."
            ):

                translated_audio = create_speech(

                    translated,

                    target,

                    gender

                )

            st.divider()

            st.subheader("🔊 Translated Voice")

            st.audio(
                translated_audio,
                format="audio/mp3"
            )

            st.download_button(

                "⬇️ Download translated audio",

                data=translated_audio,

                file_name="translated_audio.mp3",

                mime="audio/mpeg",

                use_container_width=True

            )

            st.success("Your translation is ready!")

        except Exception as error:

            st.error(
                "An error occurred while processing your voice."
            )

            st.write(str(error))


# ==========================================
# 10. FOOTER
# ==========================================

st.divider()

st.markdown(
    """
    <p style="text-align:center; color:gray;">
    AI-Powered Urdu ↔ Persian Translator
    <br>
    Powered by Gemini, Python and Streamlit
    </p>
    """,
    unsafe_allow_html=True
)
