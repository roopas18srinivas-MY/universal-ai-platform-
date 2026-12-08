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
// TEMPORARY fake AI. In Stage F10 the inside of this function becomes a
// fetch() call to the FastAPI backend (the same KG-RAG pipeline as the chatbot).
async function getAIReply(question, room) {
  await new Promise(function (resolve) { setTimeout(resolve, 1000); });
  return 'Demo answer for "' + question + '" (topic: ' + (room.topic || "general") + ").";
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
    const reply = await getAIReply(question, room);
    addMessage(room, "AI Assistant", reply, "bot");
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

renderRooms();