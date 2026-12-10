const roomListEl = document.getElementById("room-list");
const memberListEl = document.getElementById("member-list");
const messagesEl = document.getElementById("messages");
const msgInput = document.getElementById("msg-input");
const sendBtn = document.getElementById("send-btn");
const aiBtn = document.getElementById("ai-btn");
const inviteInput = document.getElementById("invite-input");
const inviteBtn = document.getElementById("invite-btn");
const inviteMsg = document.getElementById("invite-msg");
const createMsg = document.getElementById("create-msg");
const campusLoadStatus = document.getElementById("campus-load-status");
const campusInfoEl = document.getElementById("campus-information");
const departmentListEl = document.getElementById("campus-departments");
const announcementListEl = document.getElementById("campus-announcements");
const eventListEl = document.getElementById("campus-events");
const campusAdminEl = document.getElementById("campus-admin");
const campusAdminStatus = document.getElementById("campus-admin-status");

const CURRENT_USER = "You";

// Sample data. In Stage F10 this will come from the backend.
let rooms = [
  {
    id: 1,
    name: "Machine Learning Study Group",
    topic: "Machine Learning",
    members: [
      { name: "You", status: "Joined" },
      { name: "Anil", status: "Joined" },
      { name: "Bhavya", status: "Joined" }
    ],
    messages: [
      { sender: "Anil", text: "Has anyone understood backpropagation?", type: "other" },
      { sender: "Bhavya", text: "I can share my notes. You can also type @ai to ask the assistant.", type: "other" }
    ]
  },
  {
    id: 2,
    name: "DBMS Exam Prep",
    topic: "Databases",
    members: [
      { name: "You", status: "Joined" },
      { name: "Charan", status: "Joined" }
    ],
    messages: []
  }
];
let nextId = 3;
let activeId = null;

function getActiveRoom() {
  return rooms.find(function (r) { return r.id === activeId; });
}

/* ---------- Rooms list ---------- */
function renderRooms() {
  roomListEl.innerHTML = "";
  rooms.forEach(function (room) {
    const div = document.createElement("div");
    div.className = "room-item" + (room.id === activeId ? " active" : "");

    const name = document.createElement("strong");
    name.textContent = room.name;
    const info = document.createElement("small");
    const joined = room.members.filter(function (m) { return m.status === "Joined"; }).length;
    info.textContent = (room.topic ? room.topic + " · " : "") + joined + " member(s)";

    div.append(name, info);
    div.addEventListener("click", function () { openRoom(room.id); });
    roomListEl.appendChild(div);
  });
}

/* ---------- Messages ---------- */
function buildMessageElement(msg) {
  const div = document.createElement("div");
  div.className = "msg " + msg.type; // user, other or bot

  if (msg.type !== "user") {
    const sender = document.createElement("div");
    sender.className = "sender";
    sender.textContent = msg.sender;
    div.appendChild(sender);
  }
  const text = document.createElement("div");
  text.textContent = msg.text;
  div.appendChild(text);
  return div;
}

function renderMessages(room) {
  messagesEl.innerHTML = "";
  if (room.messages.length === 0) {
    const hint = document.createElement("p");
    hint.className = "empty-hint";
    hint.textContent = "No messages yet. Say hello!";
    messagesEl.appendChild(hint);
    return;
  }
  room.messages.forEach(function (m) {
    messagesEl.appendChild(buildMessageElement(m));
  });
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

// Add a message to a room. It is only drawn if that room is open.
function addMessage(room, sender, text, type) {
  const msg = { sender: sender, text: text, type: type };
  room.messages.push(msg);
  if (room.id === activeId) {
    const hint = messagesEl.querySelector(".empty-hint");
    if (hint) hint.remove();
    messagesEl.appendChild(buildMessageElement(msg));
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }
}

/* ---------- Members ---------- */
function renderMembers(room) {
  memberListEl.innerHTML = "";
  room.members.forEach(function (m) {
    const row = document.createElement("div");
    row.className = "member-row";
    const name = document.createElement("span");
    name.textContent = "👤 " + m.name;
    const badge = document.createElement("span");
    badge.className = "badge" + (m.status === "Joined" ? " done" : "");
    badge.textContent = m.status;
    row.append(name, badge);
    memberListEl.appendChild(row);
  });
}

/* ---------- Open a room ---------- */
function openRoom(id) {
  activeId = id;
  const room = getActiveRoom();

  document.getElementById("room-title").textContent = room.name;
  document.getElementById("room-subtitle").textContent =
    room.topic ? "Topic: " + room.topic : "General discussion";

  renderRooms();
  renderMessages(room);
  renderMembers(room);

  msgInput.disabled = false;
  sendBtn.disabled = false;
  aiBtn.disabled = false;
  inviteInput.disabled = false;
  inviteBtn.disabled = false;
  inviteMsg.textContent = "";
  msgInput.focus();
}

/* ---------- Create room ---------- */
document.getElementById("create-btn").addEventListener("click", function () {
  const nameInput = document.getElementById("room-name");
  const topicInput = document.getElementById("room-topic");
  const name = nameInput.value.trim();

  if (name.length < 3) {
    createMsg.textContent = "Room name must be at least 3 characters.";
    return;
  }
  createMsg.textContent = "";

  const room = {
    id: nextId++,
    name: name,
    topic: topicInput.value.trim(),
    members: [{ name: CURRENT_USER, status: "Joined" }],
    messages: []
  };
  rooms.push(room);
  nameInput.value = "";
  topicInput.value = "";
  openRoom(room.id);
});

/* ---------- AI assistant ---------- */
async function getAIReply(question, room) {
  return PlatformChat.sendMessage(
    (room.topic ? "For the campus discussion topic " + room.topic + ", " : "") + question,
    room.name
  );
}

/* ---------- Send a message ---------- */
async function sendMessage() {
  const room = getActiveRoom();
  const text = msgInput.value.trim();
  if (!room || text === "") return;

  addMessage(room, CURRENT_USER, text, "user");
  msgInput.value = "";

  // Messages starting with @ai also go to the AI assistant
  if (text.toLowerCase().startsWith("@ai")) {
    const question = text.slice(3).trim();
    if (question === "") {
      addMessage(room, "AI Assistant", "Please type your question after @ai.", "bot");
      return;
    }
    try {
      const reply = await getAIReply(question, room);
      addMessage(room, "AI Assistant", reply, "bot");
    } catch (error) {
      addMessage(room, "AI Assistant", error.message, "bot");
    }
  }
}

sendBtn.addEventListener("click", sendMessage);
msgInput.addEventListener("keydown", function (e) {
  if (e.key === "Enter") sendMessage();
});
// The @ai button just pre-fills the box
aiBtn.addEventListener("click", function () {
  msgInput.value = "@ai ";
  msgInput.focus();
});

/* ---------- Invite a user ---------- */
inviteBtn.addEventListener("click", function () {
  const room = getActiveRoom();
  const value = inviteInput.value.trim();
  if (!room) return;

  if (value === "") {
    inviteMsg.style.color = "#dc2626";
    inviteMsg.textContent = "Enter a username or email.";
    return;
  }
  const exists = room.members.some(function (m) {
    return m.name.toLowerCase() === value.toLowerCase();
  });
  if (exists) {
    inviteMsg.style.color = "#dc2626";
    inviteMsg.textContent = value + " is already in this room.";
    return;
  }

  room.members.push({ name: value, status: "Invited" });
  renderMembers(room);
  renderRooms();
  inviteInput.value = "";
  inviteMsg.style.color = "#065f46";
  inviteMsg.textContent = "Invitation sent to " + value + " (demo).";
});

inviteInput.addEventListener("keydown", function (e) {
  if (e.key === "Enter") inviteBtn.click();
});

function addCampusItem(container, title, detail) {
  const item = document.createElement("p");
  const heading = document.createElement("strong");
  heading.textContent = title;
  item.appendChild(heading);
  if (detail) {
    item.appendChild(document.createElement("br"));
    item.appendChild(document.createTextNode(detail));
  }
  container.appendChild(item);
}

function showCampusRequestError(result) {
  if (result.status === 401) {
    App.goToLogin();
    return "Your session has expired.";
  }
  if (result.failure === "network") return "The campus service is unavailable.";
  return App.messageFrom(result.data) || "Campus information could not be loaded.";
}

async function loadCampusContent() {
  const results = await Promise.all([
    App.request("GET", "/api/campus/info", undefined, { auth: true }),
    App.request("GET", "/api/campus/departments", undefined, { auth: true }),
    App.request("GET", "/api/campus/announcements", undefined, { auth: true }),
    App.request("GET", "/api/campus/events", undefined, { auth: true })
  ]);
  const failed = results.find(function (result) { return !result.ok; });
  if (failed) {
    campusLoadStatus.textContent = showCampusRequestError(failed);
    return;
  }

  const info = results[0].data;
  if (info) {
    addCampusItem(campusInfoEl, info.name, info.description || info.address || "");
    if (info.website_url) addCampusItem(campusInfoEl, "Website", info.website_url);
  } else {
    campusInfoEl.textContent = "Campus information has not been added yet.";
  }

  results[1].data.forEach(function (department) {
    addCampusItem(departmentListEl, department.name, department.location || department.description || "");
  });
  results[2].data.forEach(function (announcement) {
    addCampusItem(announcementListEl, announcement.title, announcement.body);
  });
  results[3].data.forEach(function (event) {
    addCampusItem(
      eventListEl,
      event.title,
      new Date(event.starts_at).toLocaleString() + (event.location ? " · " + event.location : "")
    );
  });
  campusLoadStatus.textContent = "";
}

async function enableAdminControls() {
  const result = await App.request("GET", "/api/auth/me", undefined, { auth: true });
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (result.ok && result.data && result.data.is_admin) {
    campusAdminEl.hidden = false;
  }
}

async function createCampusItem(path, payload) {
  campusAdminStatus.textContent = "";
  const result = await App.request("POST", path, payload, { auth: true });
  if (result.status === 401) {
    App.goToLogin();
    return false;
  }
  if (!result.ok) {
    campusAdminStatus.textContent =
      App.messageFrom(result.data) || "Could not save campus content.";
    return false;
  }
  campusAdminStatus.textContent = "Campus content saved.";
  await loadCampusContent();
  return true;
}

document.getElementById("add-department-btn").addEventListener("click", async function () {
  const nameInput = document.getElementById("department-name");
  const name = nameInput.value.trim();
  if (!name) {
    campusAdminStatus.textContent = "Enter a department name.";
    return;
  }
  if (await createCampusItem("/api/campus/admin/departments", { name: name })) {
    nameInput.value = "";
  }
});

document.getElementById("add-announcement-btn").addEventListener("click", async function () {
  const titleInput = document.getElementById("announcement-title");
  const bodyInput = document.getElementById("announcement-body");
  const title = titleInput.value.trim();
  const body = bodyInput.value.trim();
  if (!title || !body) {
    campusAdminStatus.textContent = "Enter an announcement title and details.";
    return;
  }
  if (await createCampusItem("/api/campus/admin/announcements", {
    title: title,
    body: body,
    is_published: true
  })) {
    titleInput.value = "";
    bodyInput.value = "";
  }
});

document.getElementById("add-event-btn").addEventListener("click", async function () {
  const title = document.getElementById("event-title").value.trim();
  const description = document.getElementById("event-description").value.trim();
  const startsAt = document.getElementById("event-starts-at").value;
  const location = document.getElementById("event-location").value.trim();
  if (!title || !description || !startsAt) {
    campusAdminStatus.textContent = "Enter an event title, details, and start time.";
    return;
  }
  const saved = await createCampusItem("/api/campus/admin/events", {
    title: title,
    description: description,
    starts_at: new Date(startsAt).toISOString(),
    location: location || null,
    is_published: true
  });
  if (saved) {
    document.getElementById("event-title").value = "";
    document.getElementById("event-description").value = "";
    document.getElementById("event-starts-at").value = "";
    document.getElementById("event-location").value = "";
  }
});

renderRooms();
loadCampusContent();
enableAdminControls();