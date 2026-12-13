const generateBtn = document.getElementById("generate-btn");
const errorEl = document.getElementById("error");
const progressCard = document.getElementById("progress-card");
const progressFill = document.getElementById("progress-fill");
const stepListEl = document.getElementById("step-list");
const resultEl = document.getElementById("video-result");
const historyEl = document.getElementById("history-list");

const STEPS = [
  "Preparing the storyboard",
  "Creating the voice narration",
  "Recording the video with voice in your browser",
  "Saving the rendered video"
];

// Timing around each spoken slide, in seconds.
const SLIDE_LEAD_SECONDS = 0.3;
const SLIDE_TAIL_SECONDS = 0.6;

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

// Splits text into lines that fit maxWidth using the context's current font.
function wrapLines(context, text, maxWidth) {
  const words = String(text).split(/\s+/).filter(Boolean);
  const lines = [];
  let line = "";
  words.forEach(function (word) {
    const candidate = line ? line + " " + word : word;
    if (context.measureText(candidate).width > maxWidth && line) {
      lines.push(line);
      line = word;
    } else {
      line = candidate;
    }
  });
  if (line) lines.push(line);
  return lines;
}

function wrapText(context, text, x, y, maxWidth, lineHeight) {
  wrapLines(context, text, maxWidth).forEach(function (line, i) {
    context.fillText(line, x, y + i * lineHeight);
  });
}

// Keeps only usable slides from the backend storyboard (no placeholder content added).
// Each slide remembers its position in the stored storyboard: the server speaks
// the slide at that position.
function normalizeStoryboard(storyboard) {
  if (!Array.isArray(storyboard)) return [];
  return storyboard
    .map(function (slide, index) {
      if (!slide || typeof slide.title !== "string" || typeof slide.narration !== "string") {
        return null;
      }
      return { title: slide.title.trim(), narration: slide.narration.trim(), index: index };
    })
    .filter(function (slide) { return slide && slide.narration; });
}

function drawSlide(context, slide, topic, level, language, index, count) {
  if (!slide) return;
  const canvas = context.canvas;
  const maxWidth = canvas.width - 144;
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
  const titleLines = wrapLines(context, slide.title, maxWidth).slice(0, 3);
  titleLines.forEach(function (line, i) {
    context.fillText(line, 72, 220 + i * 72);
  });

  // AI narration can be longer than placeholder text: shrink the font to fit,
  // and start below the title if it wrapped onto several lines.
  const narrationTop = Math.max(380, 220 + Math.max(titleLines.length - 1, 0) * 72 + 100);
  const bottomLimit = canvas.height - 110;
  let fontSize = 34;
  let lineHeight = 48;
  let lines = [];
  let fits = false;
  for (fontSize = 34; fontSize >= 20; fontSize -= 2) {
    lineHeight = Math.round(fontSize * 1.41);
    context.font = fontSize + "px Arial";
    lines = wrapLines(context, slide.narration, maxWidth);
    if (narrationTop + (lines.length - 1) * lineHeight <= bottomLimit) {
      fits = true;
      break;
    }
  }
  if (!fits) {
    fontSize = 20;
    lineHeight = Math.round(fontSize * 1.41);
    context.font = fontSize + "px Arial";
    lines = wrapLines(context, slide.narration, maxWidth);
    const maxLines = Math.max(1, Math.floor((bottomLimit - narrationTop) / lineHeight) + 1);
    if (lines.length > maxLines) {
      lines = lines.slice(0, maxLines);
      lines[maxLines - 1] = lines[maxLines - 1] + "…";
    }
  }
  context.fillStyle = "#e5f3f7";
  lines.forEach(function (line, i) {
    context.fillText(line, 72, narrationTop + i * lineHeight);
  });

  context.fillStyle = "#b8e3f0";
  context.font = "24px Arial";
  context.fillText(topic, 72, canvas.height - 70);
  context.fillText((index + 1) + " / " + count, canvas.width - 140, canvas.height - 70);
}

// Asks the backend to speak one slide and decodes the returned WAV audio.
async function fetchNarration(projectId, slideIndex, audioCtx) {
  const session = App.getSession();
  if (!session) {
    App.goToLogin();
    throw new Error("Your session has expired.");
  }
  let lastMessage = "The voice service is unavailable. Please try again.";
  for (let attempt = 0; attempt < 3; attempt++) {
    let response;
    try {
      response = await fetch(
        App.API_BASE + "/api/video/projects/" + projectId + "/narration/" + slideIndex,
        { method: "POST", headers: { Authorization: "Bearer " + session.access_token } }
      );
    } catch (error) {
      throw new Error("Could not reach the server to create the voice narration.");
    }
    if (response.ok) {
      const bytes = await response.arrayBuffer();
      try {
        return await audioCtx.decodeAudioData(bytes);
      } catch (error) {
        throw new Error("The browser could not play the generated voice.");
      }
    }
    let data = null;
    try { data = await response.json(); } catch (error) { data = null; }
    lastMessage = App.messageFrom(data) || lastMessage;
    if (response.status === 401) {
      App.goToLogin();
      throw new Error("Your session has expired.");
    }
    // Busy or temporary problems are retried after a short wait; anything else is final.
    if (response.status !== 429 && response.status !== 503 && response.status !== 504) break;
    await new Promise(function (resolve) { setTimeout(resolve, 4000 * (attempt + 1)); });
  }
  throw new Error(lastMessage);
}

// Progress: 0-24 storyboard, 25-49 voice narration, 50-99 recording, 100 saving.
async function renderStoryboard(project, audioCtx, onProgress) {
  if (!window.MediaRecorder || !HTMLCanvasElement.prototype.captureStream) {
    throw new Error("This browser cannot record canvas videos. Use a recent Chrome or Edge.");
  }
  const slides = normalizeStoryboard(project.storyboard);
  if (slides.length === 0) {
    throw new Error("The generated storyboard has no usable slides. Please try again.");
  }
  const canvas = document.createElement("canvas");
  canvas.width = 1280;
  canvas.height = 720;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Could not initialize the video canvas.");

  const mimeType = [
    "video/webm;codecs=vp9,opus",
    "video/webm;codecs=vp8,opus",
    "video/webm"
  ].find(function (type) { return MediaRecorder.isTypeSupported(type); });
  if (!mimeType) throw new Error("This browser does not support WebM video recording.");

  // 1. Create the spoken narration for every slide, one after another.
  const buffers = [];
  for (let i = 0; i < slides.length; i++) {
    onProgress(25 + Math.floor((i / slides.length) * 24));
    buffers.push(await fetchNarration(project.id, slides[i].index, audioCtx));
  }

  // 2. Lay out the timeline: each slide lasts as long as its narration.
  const starts = [];
  const lengths = [];
  let totalSeconds = 0;
  buffers.forEach(function (buffer) {
    starts.push(totalSeconds);
    const length = SLIDE_LEAD_SECONDS + buffer.duration + SLIDE_TAIL_SECONDS;
    lengths.push(length);
    totalSeconds += length;
  });

  await audioCtx.resume();
  if (audioCtx.state !== "running") {
    throw new Error("The browser blocked audio. Click Generate video again and keep this tab open.");
  }

  // 3. Record the canvas (picture) and the narration (sound) into one stream.
  const videoStream = canvas.captureStream(30);
  const audioDestination = audioCtx.createMediaStreamDestination();
  const stream = new MediaStream(
    videoStream.getVideoTracks().concat(audioDestination.stream.getAudioTracks())
  );
  function stopTracks() {
    videoStream.getTracks().forEach(function (track) { track.stop(); });
    audioDestination.stream.getTracks().forEach(function (track) { track.stop(); });
  }
  let recorder;
  try {
    recorder = new MediaRecorder(stream, {
      mimeType: mimeType,
      videoBitsPerSecond: 600000,
      audioBitsPerSecond: 96000
    });
  } catch (error) {
    stopTracks();
    throw new Error("Could not start browser video recording.");
  }

  return new Promise(function (resolve, reject) {
    const chunks = [];
    recorder.ondataavailable = function (event) {
      if (event.data && event.data.size) chunks.push(event.data);
    };
    recorder.onerror = function () {
      stopTracks();
      reject(new Error("Video recording failed in this browser."));
    };
    recorder.onstop = function () {
      stopTracks();
      const blob = new Blob(chunks, { type: mimeType });
      if (!blob.size) {
        reject(new Error("The browser produced an empty video."));
      } else {
        resolve(blob);
      }
    };
    recorder.start(1000);

    // The audio clock drives both the sound and the slides, so they stay in sync.
    const timelineStart = audioCtx.currentTime + 0.3;
    buffers.forEach(function (buffer, i) {
      const source = audioCtx.createBufferSource();
      source.buffer = buffer;
      source.connect(audioDestination);
      source.start(timelineStart + starts[i] + SLIDE_LEAD_SECONDS);
    });

    function drawFrame() {
      try {
        const elapsed = Math.max(0, audioCtx.currentTime - timelineStart);
        let slideIndex = slides.length - 1;
        for (let i = 0; i < slides.length; i++) {
          if (elapsed < starts[i] + lengths[i]) {
            slideIndex = i;
            break;
          }
        }
        drawSlide(
          context,
          slides[slideIndex],
          project.topic,
          project.level,
          project.language,
          slideIndex,
          slides.length
        );
        onProgress(50 + Math.min(Math.floor((elapsed / totalSeconds) * 49), 49));
        if (elapsed >= totalSeconds) {
          onProgress(100);
          recorder.stop();
        } else {
          requestAnimationFrame(drawFrame);
        }
      } catch (error) {
        // An exception inside a frame callback would otherwise leave the recorder
        // running and the promise pending forever.
        stopTracks();
        try {
          if (recorder.state !== "inactive") recorder.stop();
        } catch (stopError) { /* already stopped */ }
        reject(new Error("Could not draw the video slides."));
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

  // Created right here, inside the click, so the browser allows sound to run.
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) {
    displayError("This browser cannot record audio. Use a recent Chrome or Edge.");
    return;
  }
  const audioCtx = new AudioContextClass();

  displayError("");
  generateBtn.disabled = true;
  progressCard.hidden = false;
  progressFill.style.width = "0%";
  showSteps(0);

  function report(percent) {
    progressFill.style.width = percent + "%";
    showSteps(percent);
  }

  try {
    const created = await App.request(
      "POST",
      "/api/video/projects",
      request,
      { auth: true, timeout: 120000}
    );
    if (!created.ok) throw responseError(created);
    report(25);

    const blob = await renderStoryboard(created.data, audioCtx, report);
    console.log("Video size MB:", (blob.size / 1048576).toFixed(1));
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
    try { audioCtx.close(); } catch (closeError) { /* already closed */ }
  }
});

loadHistory();