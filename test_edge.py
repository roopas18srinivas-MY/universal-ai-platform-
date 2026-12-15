import asyncio
import edge_tts

TESTS = [
    ("hi-IN-SwaraNeural", "नमस्ते, यह मेरे वीडियो प्रोजेक्ट के लिए एक आवाज़ परीक्षण है।", "hi.mp3"),
    ("kn-IN-SapnaNeural", "ನಮಸ್ಕಾರ, ಇದು ನನ್ನ ವೀಡಿಯೊ ಯೋಜನೆಯ ಧ್ವನಿ ಪರೀಕ್ಷೆ.", "kn.mp3"),
    ("ta-IN-PallaviNeural", "வணக்கம், இது என் வீடியோ திட்டத்திற்கான குரல் சோதனை.", "ta.mp3"),
    ("te-IN-ShrutiNeural", "నమస్కారం, ఇది నా వీడియో ప్రాజెక్ట్ కోసం వాయిస్ పరీక్ష.", "te.mp3"),
]


async def main():
    for voice, text, out in TESTS:
        try:
            await edge_tts.Communicate(text, voice).save(out)
            print("saved", out)
        except Exception as exc:
            print("FAILED", out, type(exc).__name__, exc)


asyncio.run(main())