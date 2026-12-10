// Pages shown in the sidebar: [label, file name]
const pages = [
  ["🏠 Home", "index.html"],
  ["🤖 AI Chatbot", "chatbot.html"],
  ["📚 Knowledge & Documents", "documents.html"],
  ["📊 Data Analysis", "analysis.html"],
  ["🎬 Video Generation", "video.html"],
  ["🎙️ Voice", "voice.html"],
  ["👥 Campus Connect", "campus.html"],
  ["🎓 Student Profile", "profile.html"],
  ["📈 Progress Report", "progress.html"],
  ["⚙️ Settings", "settings.html"],
];

// Find which page we are on, e.g. "chatbot.html"
let current = window.location.pathname.split("/").pop();
if (current === "") current = "index.html";

// Build the sidebar
const links = pages
  .map(([label, file]) =>
    `<a href="${file}" class="${file === current ? "active" : ""}">${label}</a>`
  )
  .join("");

const sidebar = document.getElementById("app-sidebar");
sidebar.className = "sidebar";
sidebar.innerHTML = `<div class="logo">🧠 Universal AI Platform</div>${links}`;

// Build the top bar (page title comes from the page's data-title attribute)
const title = document.body.dataset.title || "Dashboard";
const topbar = document.getElementById("app-topbar");
topbar.className = "topbar";

const heading = document.createElement("h2");
heading.textContent = title;

const chip = document.createElement("div");
chip.className = "user-chip";
chip.textContent = "👤 Student";

function readLegacyValue(key) {
  try {
    const value = JSON.parse(localStorage.getItem(key));
    return value && typeof value === "object" ? value : null;
  } catch (err) {
    return null;
  }
}

function legacySettings(value) {
  if (!value) return null;
  const languages = ["English", "Hindi", "Kannada", "Telugu", "Tamil"];
  return {
    theme: value.theme === "dark" ? "dark" : "light",
    uiLanguage: languages.indexOf(value.uiLanguage) >= 0 ? value.uiLanguage : "English",
    answerLanguage: languages.indexOf(value.answerLanguage) >= 0 ? value.answerLanguage : "English",
    showSources: typeof value.showSources === "boolean" ? value.showSources : true,
    autoSpeak: typeof value.autoSpeak === "boolean" ? value.autoSpeak : false,
  };
}

const topbarActions = document.createElement("div");
topbarActions.className = "topbar-actions";
topbarActions.appendChild(chip);

if (window.App) {
  const logoutButton = document.createElement("button");
  logoutButton.className = "btn secondary";
  logoutButton.type = "button";
  logoutButton.textContent = "Log out";
  logoutButton.addEventListener("click", function () {
    App.clearSession();
    window.location.replace("login.html");
  });
  topbarActions.appendChild(logoutButton);

  App.profileReady = App.request("GET", "/api/profile/me", undefined, { auth: true }).then(async function (result) {
    if (result.status === 401) {
      App.goToLogin();
      return null;
    }
    if (!result.ok || !result.data) return null;

    let profile = result.data;
    const preferences = Object.assign({}, profile.preferences || {});
    const legacyProfile = readLegacyValue("profile");
    const oldSettings = legacySettings(readLegacyValue("settings"));
    const update = {};
    let preferencesChanged = false;

    if (!profile.display_name && legacyProfile && typeof legacyProfile.name === "string") {
      const name = legacyProfile.name.trim().slice(0, 100);
      if (name.length >= 2) update.display_name = name;
    }
    if (!profile.bio && legacyProfile && typeof legacyProfile.bio === "string") {
      update.bio = legacyProfile.bio;
    }
    if (!preferences.student_profile && legacyProfile) {
      const fields = ["roll", "branch", "year", "college", "interests"];
      const studentProfile = {};
      fields.forEach(function (field) {
        if (typeof legacyProfile[field] === "string") {
          studentProfile[field] = legacyProfile[field].trim();
        }
      });
      if (Object.keys(studentProfile).length) {
        preferences.student_profile = studentProfile;
        preferencesChanged = true;
      }
    }
    if (!preferences.settings && oldSettings) {
      preferences.settings = oldSettings;
      preferencesChanged = true;
    }
    if (preferencesChanged) update.preferences = preferences;

    if (Object.keys(update).length) {
      const migrated = await App.request("PUT", "/api/profile/me", update, { auth: true });
      if (migrated.status === 401) {
        App.goToLogin();
        return null;
      }
      if (migrated.ok && migrated.data) profile = migrated.data;
    }

    if (profile.display_name) {
      chip.textContent = "👤 " + profile.display_name;
    } else {
      const legacyName = legacyProfile && legacyProfile.name;
      if (typeof legacyName === "string" && legacyName.trim()) {
        chip.textContent = "👤 " + legacyName.trim();
      }
    }
    const savedPreferences = profile.preferences || {};
    const settings = savedPreferences.settings || oldSettings || {};
    if (settings.theme === "dark") document.documentElement.dataset.theme = "dark";
    else delete document.documentElement.dataset.theme;
    return profile;
  });
}

topbar.append(heading, topbarActions);