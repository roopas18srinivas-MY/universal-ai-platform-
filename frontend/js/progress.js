const progressMessage = document.getElementById("progress-message");
const reportMessage = document.getElementById("report-message");
const progressList = document.getElementById("progress-list");
let topicChart = null;
let weekChart = null;
let collections = null;

function showProgressMessage(text, ok) {
  progressMessage.style.color = ok ? "#065f46" : "#dc2626";
  progressMessage.textContent = text;
}

function showReportMessage(text, ok) {
  reportMessage.style.color = ok ? "#065f46" : "#dc2626";
  reportMessage.textContent = text;
}

function requestError(result, fallback) {
  if (result.failure === "timeout") return "The request timed out. Please try again.";
  if (result.failure === "network") return "Could not reach the server. Check that the backend is running.";
  return App.messageFrom(result.data) || fallback;
}

function makeStatusSelect(status) {
  const select = document.createElement("select");
  const options = [
    ["not_started", "Not started"],
    ["in_progress", "In progress"],
    ["completed", "Completed"],
  ];
  if (!options.some(function (option) { return option[0] === status; })) {
    options.push([status, status]);
  }
  options.forEach(function (option) {
    const element = document.createElement("option");
    element.value = option[0];
    element.textContent = option[1];
    select.appendChild(element);
  });
  select.value = status;
  return select;
}

function renderProgress(records) {
  progressList.replaceChildren();
  if (records === null) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 4;
    cell.textContent = "Progress records could not be loaded.";
    row.appendChild(cell);
    progressList.appendChild(row);
    return;
  }
  if (!records.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 4;
    cell.textContent = "No learning topics tracked yet.";
    row.appendChild(cell);
    progressList.appendChild(row);
    return;
  }

  records.forEach(function (record) {
    const row = document.createElement("tr");
    const topic = document.createElement("td");
    topic.textContent = record.topic;
    const statusCell = document.createElement("td");
    const statusSelect = makeStatusSelect(record.status);
    statusCell.appendChild(statusSelect);
    const scoreCell = document.createElement("td");
    const scoreInput = document.createElement("input");
    scoreInput.type = "number";
    scoreInput.min = "0";
    scoreInput.max = "100";
    scoreInput.step = "0.1";
    scoreInput.value = record.score === null ? "" : record.score;
    scoreInput.setAttribute("aria-label", "Score for " + record.topic);
    scoreCell.appendChild(scoreInput);

    const actions = document.createElement("td");
    const saveButton = document.createElement("button");
    saveButton.type = "button";
    saveButton.className = "btn secondary";
    saveButton.textContent = "Save";
    saveButton.addEventListener("click", function () {
      updateProgress(record.id, statusSelect.value, scoreInput.value);
    });
    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "remove-btn";
    deleteButton.textContent = "Delete";
    deleteButton.addEventListener("click", function () {
      deleteProgress(record);
    });
    const actionGroup = document.createElement("div");
    actionGroup.className = "doc-actions";
    actionGroup.append(saveButton, deleteButton);
    actions.appendChild(actionGroup);

    row.append(topic, statusCell, scoreCell, actions);
    progressList.appendChild(row);
  });
}

function renderCharts(records, events) {
  if (typeof Chart === "undefined") {
    showReportMessage("Chart.js is unavailable; the data and progress records are still shown.", false);
    return;
  }

  const statusCounts = {};
  (records || []).forEach(function (record) {
    statusCounts[record.status] = (statusCounts[record.status] || 0) + 1;
  });
  const statusLabels = Object.keys(statusCounts);
  if (topicChart) topicChart.destroy();
  topicChart = new Chart(document.getElementById("topic-chart"), {
    type: "bar",
    data: {
      labels: statusLabels,
      datasets: [{
        label: "Learning records",
        data: statusLabels.map(function (status) { return statusCounts[status]; }),
        backgroundColor: "#4f46e5",
      }],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
    },
  });

  const labels = [];
  const values = [];
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const dailyCounts = {};
  for (let daysAgo = 6; daysAgo >= 0; daysAgo -= 1) {
    const date = new Date(today);
    date.setDate(today.getDate() - daysAgo);
    const key = date.toDateString();
    labels.push(date.toLocaleDateString(undefined, { weekday: "short" }));
    dailyCounts[key] = 0;
  }
  (events || []).forEach(function (event) {
    const date = new Date(event.timestamp);
    if (!Number.isNaN(date.getTime())) {
      const key = date.toDateString();
      if (Object.prototype.hasOwnProperty.call(dailyCounts, key)) dailyCounts[key] += 1;
    }
  });
  Object.keys(dailyCounts).forEach(function (key) {
    values.push(dailyCounts[key]);
  });

  if (weekChart) weekChart.destroy();
  weekChart = new Chart(document.getElementById("week-chart"), {
    type: "line",
    data: {
      labels: labels,
      datasets: [{
        label: "Saved records",
        data: values,
        borderColor: "#059669",
        backgroundColor: "rgba(5,150,105,0.15)",
        fill: true,
        tension: 0.3,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
    },
  });
}

function renderRecentActivity(events) {
  const list = document.getElementById("activity-list");
  list.replaceChildren();
  if (!events.length) {
    const item = document.createElement("li");
    item.textContent = "No recent activity records are available.";
    list.appendChild(item);
    return;
  }
  events.slice(0, 10).forEach(function (event) {
    const item = document.createElement("li");
    item.textContent = event.text;
    const date = document.createElement("small");
    date.textContent = event.when;
    item.appendChild(date);
    list.appendChild(item);
  });
}

async function loadReport() {
  const result = await PlatformActivity.loadCollections();
  if (!result) return;
  collections = result.collections;

  const profile = collections.profile || {};
  const student = profile.preferences && profile.preferences.student_profile
    ? profile.preferences.student_profile
    : {};
  document.getElementById("student-name").textContent = profile.display_name || "Student";
  document.getElementById("student-info").textContent =
    [student.roll, student.branch, student.year].filter(Boolean).join(" · ");
  document.getElementById("report-date").textContent =
    "Report generated on " + new Date().toLocaleDateString();

  const conversations = collections.conversations;
  const documents = collections.documents;
  const progress = collections.progress;
  document.getElementById("stat-documents").textContent =
    documents === null ? "Unavailable" : String(documents.length);
  document.getElementById("stat-conversations").textContent =
    conversations === null ? "Unavailable" : String(conversations.length);
  document.getElementById("stat-progress").textContent =
    progress === null ? "Unavailable" : String(progress.length);

  const questionCount = await PlatformActivity.countUserQuestions(conversations);
  document.getElementById("stat-questions").textContent =
    questionCount === null ? "Unavailable" : String(questionCount);

  const events = PlatformActivity.recentEvents(collections);
  renderProgress(progress);
  renderCharts(progress, events);
  renderRecentActivity(events);

  if (result.errors.length || questionCount === null) {
    showReportMessage("Some account activity could not be loaded. Unavailable values are not estimated.", false);
  } else if (typeof Chart === "undefined") {
    showReportMessage("Chart.js is unavailable; the data and progress records are still shown.", false);
  } else {
    showReportMessage("", true);
  }
}

async function updateProgress(recordId, status, scoreText) {
  const score = scoreText.trim() === "" ? null : Number(scoreText);
  if (score !== null && (!Number.isFinite(score) || score < 0 || score > 100)) {
    showProgressMessage("Score must be between 0 and 100.", false);
    return;
  }
  const result = await App.request("PUT", "/api/progress/" + recordId, {
    status: status,
    score: score,
  }, { auth: true });
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showProgressMessage(requestError(result, "Could not update this progress record."), false);
    return;
  }
  showProgressMessage("Progress record saved.", true);
  await loadReport();
}

async function deleteProgress(record) {
  if (!confirm("Delete progress for \"" + record.topic + "\"?")) return;
  const result = await App.request(
    "DELETE",
    "/api/progress/" + record.id,
    undefined,
    { auth: true }
  );
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showProgressMessage(requestError(result, "Could not delete this progress record."), false);
    return;
  }
  showProgressMessage("Progress record deleted.", true);
  await loadReport();
}

document.getElementById("progress-form").addEventListener("submit", async function (event) {
  event.preventDefault();
  const topic = document.getElementById("progress-topic").value.trim();
  const scoreValue = document.getElementById("progress-score").value.trim();
  const score = scoreValue === "" ? null : Number(scoreValue);
  if (!topic) {
    showProgressMessage("Enter a topic to track.", false);
    return;
  }
  if (score !== null && (!Number.isFinite(score) || score < 0 || score > 100)) {
    showProgressMessage("Score must be between 0 and 100.", false);
    return;
  }

  const addButton = document.getElementById("progress-add-btn");
  addButton.disabled = true;
  const result = await App.request("POST", "/api/progress", {
    topic: topic,
    status: document.getElementById("progress-status").value,
    score: score,
  }, { auth: true });
  addButton.disabled = false;
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showProgressMessage(requestError(result, "Could not add this progress record."), false);
    return;
  }

  this.reset();
  showProgressMessage("Progress record added.", true);
  await loadReport();
});

document.getElementById("print-btn").addEventListener("click", function () {
  window.print();
});

loadReport();
