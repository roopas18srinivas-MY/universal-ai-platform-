const studentFields = ["roll", "branch", "year", "college", "interests"];
const messageEl = document.getElementById("message");
const saveButton = document.getElementById("save-btn");
let currentProfile = null;

function updateHeader() {
  const name = document.getElementById("name").value.trim();
  const branch = document.getElementById("branch").value;
  const year = document.getElementById("year").value;

  document.getElementById("head-name").textContent = name || "Your name";
  document.getElementById("head-info").textContent =
    [branch, year].filter(Boolean).join(" · ") || "Fill in your details below";

  const initials = name.split(" ").filter(Boolean).slice(0, 2)
    .map(function (word) { return word[0].toUpperCase(); }).join("");
  document.getElementById("avatar").textContent = initials || "S";
}

function showMessage(text, ok) {
  messageEl.style.color = ok ? "#065f46" : "#dc2626";
  messageEl.textContent = text;
}

function populateProfile(profile, user) {
  const preferences = profile.preferences || {};
  const student = preferences.student_profile || {};

  document.getElementById("name").value = profile.display_name || "";
  document.getElementById("email").value = user.email || "";
  document.getElementById("bio").value = profile.bio || "";
  studentFields.forEach(function (field) {
    document.getElementById(field).value = student[field] || "";
  });
  updateHeader();
}

async function loadProfile() {
  saveButton.disabled = true;
  if (App.profileReady) await App.profileReady;
  const results = await Promise.all([
    App.request("GET", "/api/profile/me", undefined, { auth: true }),
    App.request("GET", "/api/auth/me", undefined, { auth: true }),
  ]);
  const profileResult = results[0];
  const userResult = results[1];

  if (!profileResult.ok || !userResult.ok) {
    if (profileResult.status === 401 || userResult.status === 401) {
      App.goToLogin();
      return;
    }
    showMessage("Could not load your profile. Please try again.", false);
    return;
  }

  currentProfile = profileResult.data;
  const displayProfile = Object.assign({}, currentProfile);
  const legacy = (function () {
    try { return JSON.parse(localStorage.getItem("profile")); } catch (err) { return null; }
  })();
  if (!displayProfile.display_name && legacy && typeof legacy.name === "string") {
    displayProfile.display_name = legacy.name;
    displayProfile.bio = legacy.bio || "";
    const preferences = Object.assign({}, displayProfile.preferences || {});
    if (!preferences.student_profile) {
      preferences.student_profile = {};
      studentFields.forEach(function (field) {
        if (typeof legacy[field] === "string") preferences.student_profile[field] = legacy[field];
      });
    }
    displayProfile.preferences = preferences;
  }
  populateProfile(displayProfile, userResult.data);
  if (!currentProfile.display_name && displayProfile.display_name) {
    messageEl.style.color = "#b45309";
    messageEl.textContent = "Older browser profile loaded. Save it to move it to your account.";
  }
  saveButton.disabled = false;
}

document.getElementById("save-btn").addEventListener("click", async function () {
  const displayName = document.getElementById("name").value.trim();
  if (displayName.length < 2) {
    showMessage("Please enter your full name.", false);
    return;
  }

  const previousLabel = saveButton.textContent;
  saveButton.disabled = true;
  saveButton.textContent = "Saving...";

  const latest = await App.request("GET", "/api/profile/me", undefined, { auth: true });
  if (latest.status === 401) {
    App.goToLogin();
    return;
  }
  if (!latest.ok || !latest.data) {
    saveButton.disabled = false;
    saveButton.textContent = previousLabel;
    showMessage("Could not verify your saved profile data. Please try again.", false);
    return;
  }
  currentProfile = latest.data;
  const preferences = Object.assign({}, currentProfile.preferences || {});
  if (!preferences.settings) {
    try {
      const oldSettings = JSON.parse(localStorage.getItem("settings"));
      if (oldSettings && typeof oldSettings === "object") preferences.settings = oldSettings;
    } catch (err) {
      // Ignore malformed legacy settings while preserving valid server preferences.
    }
  }
  preferences.student_profile = {};
  studentFields.forEach(function (field) {
    preferences.student_profile[field] = document.getElementById(field).value.trim();
  });

  const result = await App.request("PUT", "/api/profile/me", {
    display_name: displayName,
    bio: document.getElementById("bio").value.trim(),
    preferences: preferences,
  }, { auth: true });

  saveButton.disabled = false;
  saveButton.textContent = previousLabel;
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showMessage(
      result.data && result.data.detail ? result.data.detail : "Could not save your profile. Please try again.",
      false
    );
    return;
  }

  currentProfile = result.data;
  updateHeader();
  showMessage("Profile saved to your account.", true);
});

["name", "branch", "year"].forEach(function (id) {
  document.getElementById(id).addEventListener("input", updateHeader);
});

loadProfile();
