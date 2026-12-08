const DEFAULTS = {
  theme: "light",
  uiLanguage: "English",
  answerLanguage: "English",
  showSources: true,
  autoSpeak: false
};

const themeEl = document.getElementById("theme");
const uiLangEl = document.getElementById("ui-language");
const answerLangEl = document.getElementById("answer-language");
const sourcesEl = document.getElementById("show-sources");
const speakEl = document.getElementById("auto-speak");
const messageEl = document.getElementById("message");

// Read saved settings and fill in anything missing with the defaults
function loadSettings() {
  try {
    const saved = JSON.parse(localStorage.getItem("settings"));
    return Object.assign({}, DEFAULTS, saved);
  } catch (e) {
    return Object.assign({}, DEFAULTS);
  }
}

let settings = loadSettings();

// Show the saved values on the page
themeEl.value = settings.theme;
uiLangEl.value = settings.uiLanguage;
answerLangEl.value = settings.answerLanguage;
sourcesEl.checked = settings.showSources;
speakEl.checked = settings.autoSpeak;

// Save every time something changes
// In Stage F10 these will also be sent to the backend so they follow the user.
function saveSettings() {
  settings = {
    theme: themeEl.value,
    uiLanguage: uiLangEl.value,
    answerLanguage: answerLangEl.value,
    showSources: sourcesEl.checked,
    autoSpeak: speakEl.checked
  };

  try {
    localStorage.setItem("settings", JSON.stringify(settings));
    messageEl.style.color = "#065f46";
    messageEl.textContent = "Settings saved.";
  } catch (e) {
    messageEl.style.color = "#dc2626";
    messageEl.textContent = "Could not save. Your browser may be blocking storage.";
  }

  // Apply the theme straight away
  if (settings.theme === "dark") {
    document.documentElement.dataset.theme = "dark";
  } else {
    delete document.documentElement.dataset.theme;
  }
}

[themeEl, uiLangEl, answerLangEl, sourcesEl, speakEl].forEach(function (el) {
  el.addEventListener("change", saveSettings);
});

document.getElementById("logout-btn").addEventListener("click", function () {
  localStorage.removeItem("session");
  window.location.href = "login.html";
});

document.getElementById("clear-btn").addEventListener("click", function () {
  if (confirm("This removes your saved profile and settings from this browser. Continue?")) {
    localStorage.removeItem("profile");
    localStorage.removeItem("settings");
    localStorage.removeItem("session");
    window.location.reload();
  }
});