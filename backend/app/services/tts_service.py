"""Text-to-speech for video narration, built on the existing Gemini client."""

import io
import logging
import wave

import os
import subprocess
import sys
import tempfile

import asyncio
import edge_tts

from google import genai
from google.genai import types

from app.core.config import settings
from app.services.gemini_service import AIResponseError

logger = logging.getLogger(__name__)

# Gemini 3.8 TTS models detect the language automatically (Hindi, Kannada,
# Tamil and Telugu are supported). Switch to "gemini-3.8-flash-tts" for the
# higher-fidelity (slower, costlier) voice.
TTS_MODEL = "gemini-3.8-flash-tts"
TTS_VOICE = "Kore"

MAX_TTS_CHARS = 2000  # one slide's narration; stored narration is far shorter
_PCM_SAMPLE_RATE = 24000  # Gemini TTS raw audio: 16-bit mono at 24 kHz

_tts_client = None


def _get_tts_client():
    """Separate client for voice: speech settings need the v1beta API."""
    global _tts_client
    if _tts_client is None:
        if settings.llm_provider != "gemini" or settings.google_api_key is None:
            raise AIResponseError("AI provider is not configured.", 503)
        _tts_client = genai.Client(
            api_key=settings.google_api_key.get_secret_value(),
            http_options=types.HttpOptions(
                api_version="v1beta",
                timeout=settings.llm_timeout_seconds * 1000,
            ),
        )
    return _tts_client

def _pcm_to_wav(pcm: bytes) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(_PCM_SAMPLE_RATE)
        wav.writeframes(pcm)
    return buffer.getvalue()

_LOCAL_SCRIPT = (
    "import sys, pyttsx3\n"
    "text = open(sys.argv[1], encoding='utf-8').read()\n"
    "engine = pyttsx3.init()\n"
    "engine.save_to_file(text, sys.argv[2])\n"
    "engine.runAndWait()\n"
)


def _synthesize_local(text: str) -> bytes:
    """Backup voice built into Windows. Used only when Gemini's quota is used up."""
    with tempfile.TemporaryDirectory() as folder:
        text_path = os.path.join(folder, "in.txt")
        wav_path = os.path.join(folder, "out.wav")
        with open(text_path, "w", encoding="utf-8") as handle:
            handle.write(text)
        try:
            subprocess.run(
                [sys.executable, "-c", _LOCAL_SCRIPT, text_path, wav_path],
                check=True,
                timeout=60,
                capture_output=True,
            )
        except Exception as exc:
            logger.error("Local voice failed: %s", type(exc).__name__)
            raise AIResponseError("The backup voice failed. Please try again.", 503)
        if not os.path.isfile(wav_path) or os.path.getsize(wav_path) == 0:
            raise AIResponseError("The backup voice produced no audio.", 503)
        with open(wav_path, "rb") as handle:
            return handle.read()

# Free Microsoft neural voices for Indian languages (tested on this PC).
EDGE_VOICES = {
    "hindi": "hi-IN-SwaraNeural",
    "kannada": "kn-IN-SapnaNeural",
    "tamil": "ta-IN-PallaviNeural",
    "telugu": "te-IN-ShrutiNeural",
}


def _synthesize_edge(text: str, voice: str) -> bytes:
    """Speak text with an edge-tts neural voice. Returns MP3 audio."""

    async def run() -> bytes:
        audio = bytearray()
        async for chunk in edge_tts.Communicate(text, voice).stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
        return bytes(audio)

    try:
        data = asyncio.run(run())
    except Exception as exc:
        logger.error("edge-tts failed: %s %s", type(exc).__name__, exc)
        raise AIResponseError(
            "The voice service for this language is unavailable. Please try again.", 503
        )
    if not data:
        raise AIResponseError("The voice service returned no audio.", 502)
    return data

def synthesize_speech(text: str, language: str = "English") -> bytes:
    """Return WAV audio of `text` spoken aloud.

    Raises AIResponseError (safe to surface) on provider or output problems.
    """
    text = " ".join(str(text).split())[:MAX_TTS_CHARS]
    if not text:
        raise AIResponseError("There is no narration text to speak.", 422)
    edge_voice = EDGE_VOICES.get(str(language).strip().lower())
    if edge_voice:
        return _synthesize_edge(text, edge_voice)
    try:
        response = _get_tts_client().models.generate_content(
            model=TTS_MODEL,
            contents=[{"role": "user", "parts": [{"text": text}]}],
            config={
                "response_modalities": ["AUDIO"],
                "speech_config": {"voice_config": {"voice": TTS_VOICE}},
            },
        )
    except AIResponseError:
        raise
    except Exception as exc:
        provider_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
        logger.error(
            "Gemini speech request failed: %s (http_code=%s) %s",
            type(exc).__name__,
            provider_code,
            exc,
        )
        name = type(exc).__name__.lower()
        if "timeout" in name or "deadline" in name:
            raise AIResponseError("The voice service timed out. Please try again.", 504)
        if provider_code == 429:
            logger.warning("Gemini voice quota reached; using the local backup voice.")
            return _synthesize_local(text)
        raise AIResponseError(f"Gemini TTS error: {type(exc).__name__}: {exc}", 503)

    data = None
    try:
        data = response.candidates[0].content.parts[0].inline_data.data
    except (AttributeError, IndexError, TypeError):
        data = None
    if not data:
        logger.warning("Gemini returned no audio")
        raise AIResponseError("The AI returned no audio. Please try again.", 502)

    audio = bytes(data)
    # Gemini 3.8 returns a complete WAV file; older models return raw PCM.
    return audio if audio[:4] == b"RIFF" else _pcm_to_wav(audio)
