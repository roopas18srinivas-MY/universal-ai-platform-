const DEFAULTS = {
  theme: "light",
  uiLanguage: "English",
  answerLanguage: "English",
  showSources: true,
  autoSpeak: false,
};

const controls = [
  document.getElementById("theme"),
  document.getElementById("ui-language"),
  document.getElementById("answer-language"),
  document.getElementById("show-sources"),
  document.getElementById("auto-speak"),
];
const messageEl = document.getElementById("message");
let preferences = {};
let savedSettings = Object.assign({}, DEFAULTS);
let saving = false;

function showMessage(text, ok) {
  messageEl.style.color = ok ? "#065f46" : "#dc2626";
  messageEl.textContent = text;
}

function applyTheme(settings) {
  if (settings.theme === "dark") {
    document.documentElement.dataset.theme = "dark";
  } else {
    delete document.documentElement.dataset.theme;
  }
}

function updateControls(settings) {
  document.getElementById("theme").value = settings.theme;
  document.getElementById("ui-language").value = settings.uiLanguage;
  document.getElementById("answer-language").value = settings.answerLanguage;
  document.getElementById("show-sources").checked = settings.showSources;
  document.getElementById("auto-speak").checked = settings.autoSpeak;
}

function readControls() {
  return {
    theme: document.getElementById("theme").value,
    uiLanguage: document.getElementById("ui-language").value,
    answerLanguage: document.getElementById("answer-language").value,
    showSources: document.getElementById("show-sources").checked,
    autoSpeak: document.getElementById("auto-speak").checked,
  };
}

function setControlsDisabled(disabled) {
  controls.forEach(function (control) {
    control.disabled = disabled;
  });
}

async function loadSettings() {
  setControlsDisabled(true);
  if (App.profileReady) await App.profileReady;
  const result = await App.request("GET", "/api/profile/me", undefined, { auth: true });
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showMessage("Could not load your saved settings. Please reload and try again.", false);
    return;
  }

  preferences = Object.assign({}, result.data.preferences || {});
  let legacySettings = null;
  try {
    const stored = JSON.parse(localStorage.getItem("settings"));
    if (stored && typeof stored === "object") legacySettings = stored;
  } catch (err) {
    legacySettings = null;
  }
  savedSettings = Object.assign({}, DEFAULTS, preferences.settings || legacySettings || {});
  updateControls(savedSettings);
  applyTheme(savedSettings);
  setControlsDisabled(false);
  if (!preferences.settings && legacySettings) {
    await saveSettings();
    return;
  }
  showMessage("Settings loaded from your account.", true);
}

async function saveSettings() {
  if (saving) return;
  saving = true;
  setControlsDisabled(true);

  const nextSettings = readControls();
  applyTheme(nextSettings);
  const latest = await App.request("GET", "/api/profile/me", undefined, { auth: true });
  if (latest.status === 401) {
    App.goToLogin();
    return;
  }
  if (!latest.ok || !latest.data) {
    updateControls(savedSettings);
    applyTheme(savedSettings);
    showMessage("Could not verify your saved settings. Please try again.", false);
    setControlsDisabled(false);
    saving = false;
    return;
  }
  preferences = Object.assign({}, latest.data.preferences || {});
  const nextPreferences = Object.assign({}, preferences, { settings: nextSettings });
  const result = await App.request("PUT", "/api/profile/me", {
    preferences: nextPreferences,
  }, { auth: true });

  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    updateControls(savedSettings);
    applyTheme(savedSettings);
    showMessage(
      result.data && result.data.detail ? result.data.detail : "Could not save your settings. Please try again.",
      false
    );
    setControlsDisabled(false);
    saving = false;
    return;
  }

  preferences = Object.assign({}, result.data.preferences || {});
  savedSettings = Object.assign({}, DEFAULTS, preferences.settings || {});
  updateControls(savedSettings);
  applyTheme(savedSettings);
  showMessage("Settings saved to your account.", true);
  setControlsDisabled(false);
  saving = false;
}

controls.forEach(function (control) {
  control.addEventListener("change", saveSettings);
});

document.getElementById("logout-btn").addEventListener("click", function () {
  App.clearSession();
  window.location.replace("login.html");
});

document.getElementById("clear-btn").addEventListener("click", function () {
  if (confirm("Clear legacy profile and settings cached in this browser? Your account data will not be deleted.")) {
    localStorage.removeItem("profile");
    localStorage.removeItem("settings");
    showMessage("Browser cache cleared. Account data remains unchanged.", true);
  }
});

loadSettings();
