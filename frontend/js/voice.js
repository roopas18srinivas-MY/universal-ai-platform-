/* ============ Speech to text ============ */
const micBtn = document.getElementById("mic-btn");
const clearBtn = document.getElementById("clear-btn");
const micError = document.getElementById("mic-error");
const transcript = document.getElementById("transcript");
const speechLang = document.getElementById("speech-lang");
const askVoiceBtn = document.getElementById("ask-voice-btn");
const voiceChatError = document.getElementById("voice-chat-error");
const voiceReply = document.getElementById("voice-reply");
const speakReplyBtn = document.getElementById("speak-reply-btn");

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let listening = false;
let finalText = "";

if (!SpeechRecognition) {
  micError.textContent = "Speech recognition is not supported in this browser. Please use Chrome or Edge.";
  micBtn.disabled = true;
} else {
  recognition = new SpeechRecognition();
  recognition.continuous = true;      // keep listening until stopped
  recognition.interimResults = true;  // show words while speaking

  recognition.onresult = function (event) {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const text = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalText += text + " ";
      } else {
        interim += text;
      }
    }
    transcript.value = finalText + interim;
  };

  recognition.onerror = function (event) {
    if (event.error === "not-allowed") {
      micError.textContent = "Microphone access was blocked. Click the lock icon in the address bar and allow the microphone.";
    } else if (event.error === "no-speech") {
      micError.textContent = "No speech detected. Try again.";
    } else {
      micError.textContent = "Error: " + event.error;
    }
  };

  recognition.onend = function () {
    listening = false;
    micBtn.textContent = "🎙️ Start listening";
    micBtn.classList.remove("recording");
  };
}

micBtn.addEventListener("click", function () {
  if (!recognition) return;
  micError.textContent = "";

  if (listening) {
    recognition.stop();
  } else {
    finalText = transcript.value ? transcript.value + " " : "";
    recognition.lang = speechLang.value;
    recognition.start();
    listening = true;
    micBtn.textContent = "⏹ Stop listening";
    micBtn.classList.add("recording");
  }
});

clearBtn.addEventListener("click", function () {
  transcript.value = "";
  finalText = "";
});

/* ============ Text to speech ============ */
const speakText = document.getElementById("speak-text");
const voiceSelect = document.getElementById("voice-select");
const rateInput = document.getElementById("rate");
const rateLabel = document.getElementById("rate-label");
const speakBtn = document.getElementById("speak-btn");
const stopBtn = document.getElementById("stop-btn");
const speakError = document.getElementById("speak-error");

let voices = [];
const LANGUAGE_CHOICES = [
  { label: "English", code: "en-US" },
  { label: "Hindi", code: "hi-IN" },
  { label: "Kannada", code: "kn-IN" },
  { label: "Tamil", code: "ta-IN" },
  { label: "Telugu", code: "te-IN" }
];

voiceSelect.innerHTML = "";
LANGUAGE_CHOICES.forEach(function (choice, i) {
  const opt = document.createElement("option");
  opt.value = i;
  opt.textContent = choice.label;
  voiceSelect.appendChild(opt);
});

if (!("speechSynthesis" in window)) {
  speakError.textContent = "Text to speech is not supported in this browser.";
  speakBtn.disabled = true;
} else {
  // Browsers load the voice list a moment after the page opens
    function loadVoices() {
    voices = window.speechSynthesis.getVoices();
  }
  loadVoices();
  window.speechSynthesis.onvoiceschanged = loadVoices;
}

rateInput.addEventListener("input", function () {
  rateLabel.textContent = rateInput.value;
});

/* Remove symbols so the voice does not say "hashtag" or "asterisk" */
function cleanForSpeech(text) {
  return text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/!\[.*?\]\(.*?\)/g, "")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/^#{1,6}\s*/gm, "")
    .replace(/^\s*[-+*]\s+/gm, "")
    .replace(/^\s*\d+\.\s+/gm, "")
    .replace(/[*_~>#|]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/* Translate the AI response into the language chosen for voice output */
async function translateForSpeech(text, languageName) {
  const prompt =
    "Translate the following text into " + languageName + ". " +
    "If it is already written in " + languageName + ", return it unchanged. " +
    "Return ONLY the translated text, with no markdown, no symbols, " +
    "no quotes and no explanation.\n\n" + text;
  const result = await PlatformChat.sendMessage(prompt, "Translation for speech");
  return typeof result === "string" ? result : JSON.stringify(result);
}

/* Long text is spoken in short pieces so Chrome does not stop early */
function splitIntoChunks(text, maxLen) {
  const sentences = text.match(/[^.!?।]+[.!?।]?/g) || [text];
  const chunks = [];
  let current = "";
  sentences.forEach(function (s) {
    if ((current + s).length > maxLen && current) {
      chunks.push(current.trim());
      current = s;
    } else {
      current += s;
    }
  });
  if (current.trim()) chunks.push(current.trim());
  return chunks;
}
const TTS_API = "http://" + (window.location.hostname || "127.0.0.1") + ":8000/api/tts";
let currentAudio = null;

async function speakWithServer(text, langCode) {
  const res = await fetch(TTS_API, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: text, lang: langCode.slice(0, 2) })
  });
  if (!res.ok) throw new Error("Server voice failed (" + res.status + ")");
  const blob = await res.blob();
  if (currentAudio) currentAudio.pause();
  currentAudio = new Audio(URL.createObjectURL(blob));
  currentAudio.playbackRate = parseFloat(rateInput.value);
  await currentAudio.play();
}

speakBtn.addEventListener("click", async function () {
  const text = speakText.value.trim();
  if (text === "") {
    speakError.textContent = "Please type some text first.";
    return;
  }
  speakError.textContent = "";
  window.speechSynthesis.cancel();
  if (currentAudio) currentAudio.pause();

  const choice = LANGUAGE_CHOICES[voiceSelect.value] || LANGUAGE_CHOICES[0];
  const prefix = choice.code.slice(0, 2);
  const match = voices.find(function (v) {
    return v.lang.toLowerCase().startsWith(prefix);
  });

  speakBtn.disabled = true;
  const oldLabel = speakBtn.textContent;
  try {
    speakBtn.textContent = "Translating...";
    let textToSpeak = await translateForSpeech(text, choice.label);
    textToSpeak = cleanForSpeech(textToSpeak);
    if (!textToSpeak) {
      throw new Error("Nothing to speak after translation. Please try again.");
    }

    if (match) {
      splitIntoChunks(textToSpeak, 180).forEach(function (chunk) {
        const utterance = new SpeechSynthesisUtterance(chunk);
        utterance.voice = match;
        utterance.lang = match.lang;
        utterance.rate = parseFloat(rateInput.value);
        window.speechSynthesis.speak(utterance);
      });
    } else {
      speakBtn.textContent = "Preparing voice...";
      await speakWithServer(textToSpeak, choice.code);
    }
  } catch (error) {
    speakError.textContent = error.message || "Could not speak the text.";
  } finally {
    speakBtn.disabled = false;
    speakBtn.textContent = oldLabel;
  }
});

stopBtn.addEventListener("click", function () {
  window.speechSynthesis.cancel();
  if (currentAudio) currentAudio.pause();
});

askVoiceBtn.addEventListener("click", async function () {
  const question = transcript.value.trim();
  voiceChatError.textContent = "";
  if (!question) {
    voiceChatError.textContent = "Record or enter a transcript before asking the assistant.";
    return;
  }

  askVoiceBtn.disabled = true;
  askVoiceBtn.textContent = "Sending...";
  try {
    const reply = await PlatformChat.sendMessage(question, "Voice conversation");
    voiceReply.value = reply;
    speakReplyBtn.disabled = false;
  } catch (error) {
    voiceChatError.textContent = error.message || "The assistant request failed.";
  } finally {
    askVoiceBtn.disabled = false;
    askVoiceBtn.textContent = "Ask AI about transcript";
  }
});

speakReplyBtn.addEventListener("click", function () {
  speakText.value = voiceReply.value;
  speakBtn.click();
});