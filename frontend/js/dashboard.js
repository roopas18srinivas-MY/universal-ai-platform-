function setStat(id, value) {
  document.getElementById(id).textContent = value === null ? "Unavailable" : String(value);
}

function renderDashboardActivity(events) {
  const list = document.getElementById("dashboard-activity");
  list.replaceChildren();
  if (!events.length) {
    const item = document.createElement("li");
    item.textContent = "No activity records are available yet.";
    list.appendChild(item);
    return;
  }
  events.slice(0, 5).forEach(function (event) {
    const item = document.createElement("li");
    item.textContent = event.text;
    const date = document.createElement("small");
    date.textContent = event.when;
    item.appendChild(date);
    list.appendChild(item);
  });
}

async function loadDashboard() {
  const message = document.getElementById("dashboard-message");
  const snapshot = await PlatformActivity.loadCollections();
  if (!snapshot) return;

  const data = snapshot.collections;
  const profile = data.profile || {};
  const conversations = data.conversations;
  document.getElementById("dashboard-greeting").textContent =
    profile.display_name ? "Welcome, " + profile.display_name : "Your activity";
  setStat("stat-documents", data.documents === null ? null : data.documents.length);
  setStat("stat-conversations", conversations === null ? null : conversations.length);
  setStat("stat-datasets", data.datasets === null ? null : data.datasets.length);

  const questions = await PlatformActivity.countUserQuestions(conversations);
  setStat("stat-questions", questions);
  renderDashboardActivity(PlatformActivity.recentEvents(data));

  if (snapshot.errors.length || questions === null) {
    message.style.color = "#b45309";
    message.textContent = "Some account activity could not be loaded. Unavailable values are not estimated.";
  } else {
    message.textContent = "";
  }
}

loadDashboard();
