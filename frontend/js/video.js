const generateBtn = document.getElementById("generate-btn");
const errorEl = document.getElementById("error");
const progressCard = document.getElementById("progress-card");
const progressFill = document.getElementById("progress-fill");
const stepListEl = document.getElementById("step-list");
const resultEl = document.getElementById("video-result");
const historyEl = document.getElementById("history-list");

const STEPS = [
  "Preparing the template storyboard",
  "Drawing the educational slides",
  "Recording a WebM video in your browser",
  "Saving the rendered video"
];

let history = [];
let currentObjectUrl = null;

function showSteps(percent) {
  const currentIndex = Math.min(Math.floor(percent / 25), STEPS.length - 1);
  stepListEl.innerHTML = "";
  STEPS.forEach(function (name, i) {
    const li = document.createElement("li");
    if (percent >= 100 || i < currentIndex) {
      li.className = "done";
      li.textContent = "✔ " + name;
    } else if (i === currentIndex) {
      li.className = "current";
      li.textContent = "⏳ " + name + "...";
    } else {
      li.textContent = "○ " + name;
    }
    stepListEl.appendChild(li);
  });
}

function displayError(message) {
  errorEl.textContent = message;
}

function responseError(result) {
  if (result.status === 401) {
    App.goToLogin();
    return new Error("Your session has expired.");
  }
  if (result.failure === "network") {
    return new Error("Cannot reach the server. Check that the backend is running.");
  }
  return new Error(App.messageFrom(result.data) || "The video request failed.");
}

function wrapText(context, text, x, y, maxWidth, lineHeight) {
  const words = text.split(/\s+/);
  let line = "";
  words.forEach(function (word) {
    const candidate = line ? line + " " + word : word;
    if (context.measureText(candidate).width > maxWidth && line) {
      context.fillText(line, x, y);
      line = word;
      y += lineHeight;
    } else {
      line = candidate;
    }
  });
  if (line) context.fillText(line, x, y);
}

function drawSlide(context, slide, topic, level, language, index, count) {
  const canvas = context.canvas;
  const gradient = context.createLinearGradient(0, 0, canvas.width, canvas.height);
  gradient.addColorStop(0, "#102a43");
  gradient.addColorStop(1, "#176b87");
  context.fillStyle = gradient;
  context.fillRect(0, 0, canvas.width, canvas.height);

  context.fillStyle = "#b8e3f0";
  context.font = "28px Arial";
  context.fillText("UNIVERSAL AI PLATFORM  |  " + level + "  |  " + language, 72, 76);

  context.fillStyle = "#ffffff";
  context.font = "bold 58px Arial";
  wrapText(context, slide.title, 72, 220, canvas.width - 144, 72);

  context.fillStyle = "#e5f3f7";
  context.font = "34px Arial";
  wrapText(context, slide.narration, 72, 380, canvas.width - 144, 48);

  context.fillStyle = "#b8e3f0";
  context.font = "24px Arial";
  context.fillText(topic, 72, canvas.height - 70);
  context.fillText((index + 1) + " / " + count, canvas.width - 140, canvas.height - 70);
}

function renderStoryboard(project, onProgress) {
  if (!window.MediaRecorder || !HTMLCanvasElement.prototype.captureStream) {
    return Promise.reject(
      new Error("This browser cannot record canvas videos. Use a recent Chrome or Edge.")
    );
  }
  const canvas = document.createElement("canvas");
  canvas.width = 1280;
  canvas.height = 720;
  const context = canvas.getContext("2d");
  if (!context) return Promise.reject(new Error("Could not initialize the video canvas."));

  const mimeType = [
    "video/webm;codecs=vp9",
    "video/webm;codecs=vp8",
    "video/webm"
  ].find(function (type) { return MediaRecorder.isTypeSupported(type); });
  if (!mimeType) {
    return Promise.reject(new Error("This browser does not support WebM video recording."));
  }

  const stream = canvas.captureStream(30);
  let recorder;
  try {
    recorder = new MediaRecorder(stream, { mimeType: mimeType });
  } catch (error) {
    stream.getTracks().forEach(function (track) { track.stop(); });
    return Promise.reject(new Error("Could not start browser video recording."));
  }

  return new Promise(function (resolve, reject) {
    const chunks = [];
    const startedAt = performance.now();
    const durationMs = project.duration_seconds * 1000;
    recorder.ondataavailable = function (event) {
      if (event.data && event.data.size) chunks.push(event.data);
    };
    recorder.onerror = function () {
      stream.getTracks().forEach(function (track) { track.stop(); });
      reject(new Error("Video recording failed in this browser."));
    };
    recorder.onstop = function () {
      stream.getTracks().forEach(function (track) { track.stop(); });
      const blob = new Blob(chunks, { type: mimeType });
      if (!blob.size) {
        reject(new Error("The browser produced an empty video."));
      } else {
        resolve(blob);
      }
    };
    recorder.start(1000);

    function drawFrame(now) {
      const elapsed = now - startedAt;
      const slideIndex = Math.min(
        Math.floor(elapsed / (durationMs / project.storyboard.length)),
        project.storyboard.length - 1
      );
      drawSlide(
        context,
        project.storyboard[slideIndex],
        project.topic,
        project.level,
        project.language,
        slideIndex,
        project.storyboard.length
      );
      onProgress(Math.min(Math.floor((elapsed / durationMs) * 100), 99));
      if (elapsed >= durationMs) {
        onProgress(100);
        recorder.stop();
      } else {
        requestAnimationFrame(drawFrame);
      }
    }
    requestAnimationFrame(drawFrame);
  });
}

async function uploadRender(projectId, blob) {
  const session = App.getSession();
  if (!session) {
    App.goToLogin();
    throw new Error("Your session has expired.");
  }
  const form = new FormData();
  form.append("file", blob, "rendered-video.webm");
  let response;
  try {
    response = await fetch(
      App.API_BASE + "/api/video/projects/" + projectId + "/render",
      {
        method: "PUT",
        headers: { Authorization: "Bearer " + session.access_token },
        body: form
      }
    );
  } catch (error) {
    throw new Error("Could not upload the rendered video. Check the server connection.");
  }
  let data = null;
  try { data = await response.json(); } catch (error) { data = null; }
  if (!response.ok) {
    if (response.status === 401) App.goToLogin();
    throw new Error(App.messageFrom(data) || "Video upload failed (error " + response.status + ").");
  }
  return data;
}

function showResult(blob) {
  if (currentObjectUrl) URL.revokeObjectURL(currentObjectUrl);
  currentObjectUrl = URL.createObjectURL(blob);
  resultEl.innerHTML = "";
  const video = document.createElement("video");
  video.src = currentObjectUrl;
  video.controls = true;
  video.width = 640;
  resultEl.appendChild(video);
}

async function loadVideoContent(projectId) {
  const session = App.getSession();
  if (!session) {
    App.goToLogin();
    return;
  }
  const response = await fetch(
    App.API_BASE + "/api/video/projects/" + projectId + "/content",
    { headers: { Authorization: "Bearer " + session.access_token } }
  );
  if (!response.ok) {
    if (response.status === 401) App.goToLogin();
    throw new Error("Could not load this video (error " + response.status + ").");
  }
  showResult(await response.blob());
}

function renderHistory() {
  historyEl.innerHTML = "";
  if (history.length === 0) {
    const empty = document.createElement("li");
    empty.textContent = "No videos generated yet.";
    historyEl.appendChild(empty);
    return;
  }
  history.forEach(function (item) {
    const li = document.createElement("li");
    li.appendChild(document.createTextNode(
      item.topic + " · " + item.level + " · " + item.language + " · " +
      Math.round(item.duration_seconds / 60) + " minute(s) · " + item.status + " "
    ));
    if (item.status === "ready") {
      const viewBtn = document.createElement("button");
      viewBtn.className = "btn secondary";
      viewBtn.type = "button";
      viewBtn.textContent = "View";
      viewBtn.addEventListener("click", async function () {
        try {
          await loadVideoContent(item.id);
          displayError("");
        } catch (error) {
          displayError(error.message);
        }
      });
      li.appendChild(viewBtn);
    }
    const deleteBtn = document.createElement("button");
    deleteBtn.className = "btn secondary";
    deleteBtn.type = "button";
    deleteBtn.textContent = "Delete";
    deleteBtn.addEventListener("click", async function () {
      const result = await App.request(
        "DELETE",
        "/api/video/projects/" + item.id,
        undefined,
        { auth: true }
      );
      if (!result.ok) {
        displayError(responseError(result).message);
        return;
      }
      history = history.filter(function (video) { return video.id !== item.id; });
      renderHistory();
    });
    li.appendChild(deleteBtn);
    historyEl.appendChild(li);
  });
}

async function loadHistory() {
  const result = await App.request("GET", "/api/video/projects", undefined, { auth: true });
  if (!result.ok) {
    displayError(responseError(result).message);
    return;
  }
  history = result.data;
  renderHistory();
}

generateBtn.addEventListener("click", async function () {
  const request = {
    topic: document.getElementById("topic").value.trim(),
    level: document.getElementById("level").value,
    language: document.getElementById("language").value,
    duration_seconds: parseInt(document.getElementById("length").value, 10) * 60
  };
  if (request.topic.length < 3) {
    displayError("Please enter a topic with at least 3 characters.");
    return;
  }

  displayError("");
  generateBtn.disabled = true;
  progressCard.hidden = false;
  progressFill.style.width = "0%";
  showSteps(0);

  try {
    const created = await App.request(
      "POST",
      "/api/video/projects",
      request,
      { auth: true }
    );
    if (!created.ok) throw responseError(created);

    const blob = await renderStoryboard(created.data, function (percent) {
      progressFill.style.width = percent + "%";
      showSteps(percent);
    });
    const saved = await uploadRender(created.data.id, blob);
    showResult(blob);
    history = [saved].concat(history.filter(function (item) {
      return item.id !== saved.id;
    }));
    renderHistory();
  } catch (error) {
    displayError(error.message || "Video generation failed.");
    loadHistory();
  } finally {
    generateBtn.disabled = false;
  }
});

loadHistory();
