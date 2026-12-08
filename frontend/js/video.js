const generateBtn = document.getElementById("generate-btn");
const errorEl = document.getElementById("error");
const progressCard = document.getElementById("progress-card");
const progressFill = document.getElementById("progress-fill");
const stepListEl = document.getElementById("step-list");
const resultEl = document.getElementById("video-result");
const historyEl = document.getElementById("history-list");

const STEPS = [
  "Writing the lesson script",
  "Creating visuals and animations",
  "Generating the voice-over",
  "Rendering the final video"
];

let history = [];

// TEMPORARY fake generator. In Stage F10 we replace the inside of this
// function with a fetch() call to the FastAPI backend, which will run
// the script, Manim, TTS and FFmpeg pipeline.
function generateVideo(request, onProgress) {
  return new Promise(function (resolve) {
    let percent = 0;
    const timer = setInterval(function () {
      percent += 5;
      onProgress(percent);
      if (percent >= 100) {
        clearInterval(timer);
        resolve({ videoUrl: null }); // the backend will send a real URL later
      }
    }, 200);
  });
}

// Draw the checklist of steps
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

function showResult(videoUrl) {
  resultEl.innerHTML = "";
  if (videoUrl) {
    const video = document.createElement("video");
    video.src = videoUrl;
    video.controls = true;
    resultEl.appendChild(video);
  } else {
    const icon = document.createElement("div");
    icon.style.fontSize = "40px";
    icon.textContent = "✅";
    const p = document.createElement("p");
    p.textContent = "Demo mode: no real video is created yet. When the backend is connected, your video will play here.";
    resultEl.append(icon, p);
  }
}

function renderHistory() {
  historyEl.innerHTML = "";
  history.forEach(function (item) {
    const li = document.createElement("li");
    li.textContent = item.topic + " · " + item.level + " · " + item.language + " · " + item.length;
    historyEl.appendChild(li);
  });
}

generateBtn.addEventListener("click", async function () {
  const request = {
    topic: document.getElementById("topic").value.trim(),
    level: document.getElementById("level").value,
    language: document.getElementById("language").value,
    length: document.getElementById("length").value
  };

  if (request.topic === "") {
    errorEl.textContent = "Please enter a topic.";
    return;
  }
  errorEl.textContent = "";

  generateBtn.disabled = true;
  progressCard.hidden = false;
  progressFill.style.width = "0%";
  showSteps(0);

  const result = await generateVideo(request, function (percent) {
    progressFill.style.width = percent + "%";
    showSteps(percent);
  });

  showResult(result.videoUrl);
  history.unshift(request); // newest first
  renderHistory();
  generateBtn.disabled = false;
});