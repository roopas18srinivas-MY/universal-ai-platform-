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

if (!("speechSynthesis" in window)) {
  speakError.textContent = "Text to speech is not supported in this browser.";
  speakBtn.disabled = true;
} else {
  // Browsers load the voice list a moment after the page opens
  function loadVoices() {
    voices = window.speechSynthesis.getVoices();
    voiceSelect.innerHTML = "";
    voices.forEach(function (v, i) {
      const opt = document.createElement("option");
      opt.value = i;
      opt.textContent = v.name + " (" + v.lang + ")";
      voiceSelect.appendChild(opt);
    });
  }
  loadVoices();
  window.speechSynthesis.onvoiceschanged = loadVoices;
}

rateInput.addEventListener("input", function () {
  rateLabel.textContent = rateInput.value;
});

speakBtn.addEventListener("click", function () {
  const text = speakText.value.trim();
  if (text === "") {
    speakError.textContent = "Please type some text first.";
    return;
  }
  speakError.textContent = "";

  window.speechSynthesis.cancel(); // stop anything already playing
  const utterance = new SpeechSynthesisUtterance(text);
  if (voices[voiceSelect.value]) {
    utterance.voice = voices[voiceSelect.value];
    utterance.lang = utterance.voice.lang;
  }
  utterance.rate = parseFloat(rateInput.value);
  window.speechSynthesis.speak(utterance);
});

stopBtn.addEventListener("click", function () {
  window.speechSynthesis.cancel();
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