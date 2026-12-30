/* Campus Connect rooms: invite link + host approval, chat and file sharing. */
const byId = function (id) { return document.getElementById(id); };
const roomListEl = byId("room-list"), memberListEl = byId("member-list"), messagesEl = byId("messages");
const msgInput = byId("msg-input"), sendBtn = byId("send-btn"), aiBtn = byId("ai-btn");
const attachBtn = byId("attach-btn"), fileInput = byId("file-input");
const shareBox = byId("share-box"), shareInput = byId("share-link");
const memberCountEl = byId("member-count"), peopleTitle = byId("people-title"), waitBanner = byId("wait-banner");
const createdBox = byId("created-box"), createdLink = byId("created-link"), createdMsg = byId("created-msg");
const inviteMsg = byId("invite-msg"), createMsg = byId("create-msg"), detailsEl = byId("room-details");
const deleteBtn = byId("delete-room-btn"), detailsBtn = byId("details-btn");

let rooms = [], activeId = null, me = null, extra = [], lastKey = "", tick = 0, shareLink = "";

async function api(method, path, body) {
  const r = await App.request(method, "/api/campus" + path, body, { auth: true });
  if (r.status === 401) App.goToLogin();
  return r;
}
function err(r, fallback) { return App.messageFrom(r.data) || fallback; }
function active() { return rooms.find(function (r) { return r.id === activeId; }); }
function authHeader() {
  try {
    const s = JSON.parse(localStorage.getItem("session"));
    if (s && s.access_token) return { Authorization: "Bearer " + s.access_token };
  } catch (e) { /* fall through */ }
  App.goToLogin();
  return null;
}
function note(parent, tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  n.textContent = text;
  parent.append(n);
  return n;
}
function size(bytes) { return bytes > 1048576 ? (bytes / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(bytes / 1024)) + " KB"; }
function say(text, ok) {
  [inviteMsg, createdMsg].forEach(function (el) { el.style.color = ok ? "#4ade80" : "#f87171"; el.textContent = text; });
}

/* ---------- Rooms list ---------- */
function renderRooms() {
  roomListEl.innerHTML = "";
  if (!rooms.length) { note(roomListEl, "p", "hint", "No rooms yet. Create one or open an invite link."); return; }
  rooms.forEach(function (room) {
    const div = document.createElement("div");
    div.className = "room-item" + (room.id === activeId ? " active" : "");
    note(div, "strong", "", room.name);
    note(div, "small", "", room.status === "requested" ? "Waiting for host approval"
      : room.status === "invited" ? "Invitation · click to respond"
      : (room.topic ? room.topic + " · " : "") + room.member_count + " member(s)");
    div.addEventListener("click", function () { openRoom(room.id); });
    roomListEl.append(div);
  });
  byId("room-search").dispatchEvent(new Event("input"));
}
async function loadRooms() {
  const before = active() && active().status;
  const r = await api("GET", "/rooms");
  if (!r.ok) { createMsg.textContent = err(r, "Could not load rooms."); return; }
  rooms = r.data || [];
  const now = active();
  if (activeId && !now) { closeRoom(); return; }
  renderRooms();
  if (now && before && before !== now.status) openRoom(now.id); // e.g. the host accepted you
}

/* ---------- Messages and files ---------- */
async function downloadFile(m) {
  const headers = authHeader();
  if (!headers) return;
  const res = await fetch(App.API_BASE + "/api/campus/rooms/" + activeId + "/messages/" + m.id + "/file", { headers: headers });
  if (!res.ok) { addExtra("Could not download the file."); return; }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url; a.download = m.file.name;
  document.body.append(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}
function buildMessage(m) {
  const mine = !m.is_ai && me && (m.user_id === me.id || m.sender === me.username);
  const div = document.createElement("div");
  div.className = "msg " + (m.is_ai ? "bot" : mine ? "user" : "other");
  if (!mine) note(div, "div", "sender", m.sender);
  if (m.text) note(div, "div", "", m.text);
  if (m.file) {
    const chip = note(div, "button", "file-chip", "📎 " + m.file.name + " (" + size(m.file.size) + ")");
    chip.type = "button";
    chip.addEventListener("click", function () { downloadFile(m); });
  }
  return div;
}
async function loadMessages(force) {
  const room = active();
  if (!room || room.status !== "joined") return;
  const r = await api("GET", "/rooms/" + room.id + "/messages");
  if (!r.ok || room.id !== activeId) return;
  const list = r.data || [];
  const key = list.length + ":" + (list.length ? list[list.length - 1].id : 0) + ":" + extra.length;
  if (!force && key === lastKey) return;
  lastKey = key;
  messagesEl.innerHTML = "";
  if (!list.length && !extra.length) note(messagesEl, "p", "empty-hint", "No messages yet. Say hello!");
  list.concat(extra).forEach(function (m) { messagesEl.append(buildMessage(m)); });
  messagesEl.scrollTop = messagesEl.scrollHeight;
}
function addExtra(text) {
  const m = { sender: "AI Assistant", text: text, is_ai: true };
  extra.push(m);
  loadMessages(true);
  return m;
}
async function uploadFile(file) {
  const room = active();
  const headers = authHeader();
  if (!room || room.status !== "joined" || !file || !headers) return;
  const form = new FormData();
  form.append("file", file);
  const status = addExtra("Uploading " + file.name + "...");
  let message = "";
  try {
    const res = await fetch(App.API_BASE + "/api/campus/rooms/" + room.id + "/files", { method: "POST", headers: headers, body: form });
    const data = await res.json().catch(function () { return {}; });
    if (!res.ok) message = App.messageFrom(data) || "Upload failed.";
  } catch (e) {
    message = "The campus service is unavailable.";
  }
  extra = extra.filter(function (x) { return x !== status; });
  if (message) addExtra(message);
  await loadMessages(true);
}
attachBtn.addEventListener("click", function () { fileInput.click(); });
fileInput.addEventListener("change", function () {
  if (fileInput.files.length) uploadFile(fileInput.files[0]);
  fileInput.value = "";
});

/* ---------- Members, join requests and room details ---------- */
async function decide(userId, action) {
  const room = active();
  if (!room) return;
  const r = await api("POST", "/rooms/" + room.id + "/members/" + userId + "/" + action);
  if (!r.ok) say(err(r, "Could not update the request."), false);
  await loadDetails();
  loadRooms();
}
function memberRow(m, room) {
  const row = document.createElement("div");
  row.className = "member-row" + (m.status === "requested" ? " waiting" : "");
  const who = document.createElement("div");
  who.className = "who";
  row.append(who);
  note(who, "span", "avatar", m.username.charAt(0).toUpperCase());
  note(who, "strong", "", m.username);
  if (m.is_owner) note(who, "span", "badge done", "Owner");
  const state = document.createElement("div");
  state.className = "member-state";
  row.append(state);
  if (m.status === "requested" && room.is_owner) {
    note(state, "span", "hint", "Wants to join");
    note(state, "button", "btn accept", "Accept").addEventListener("click", function () { decide(m.user_id, "approve"); });
    note(state, "button", "btn", "Reject").addEventListener("click", function () { decide(m.user_id, "reject"); });
  } else {
    note(state, "span", "hint", m.status === "joined" ? "Joined" : m.status === "requested" ? "Waiting" : "Invited");
  }
  return row;
}
async function loadDetails() {
  const room = active();
  if (!room || room.status !== "joined") return;
  const r = await api("GET", "/rooms/" + room.id);
  if (!r.ok || room.id !== activeId) return;
  const d = r.data;
  const joinedN = d.members.filter(function (m) { return m.status === "joined"; }).length;
  const waitingN = d.members.filter(function (m) { return m.status === "requested"; }).length;
  memberCountEl.hidden = false;
  memberCountEl.textContent = joinedN + (joinedN === 1 ? " Member" : " Members");
  peopleTitle.textContent = "People in this room (" + joinedN + ")";
  waitBanner.hidden = !(room.is_owner && waitingN > 0);
  waitBanner.textContent = waitingN + (waitingN === 1 ? " person is" : " people are") + " waiting to join. Accept to let them in.";
  memberListEl.innerHTML = "";
  d.members
    .filter(function (m) { return m.status !== "requested" || room.is_owner; })
    .sort(function (a, b) { return (b.status === "requested") - (a.status === "requested"); })
    .forEach(function (m) { memberListEl.append(memberRow(m, room)); });
  detailsEl.innerHTML = "";
  note(detailsEl, "p", "", "Owner: " + d.owner);
  note(detailsEl, "p", "", "Topic: " + (d.topic || "General discussion"));
  note(detailsEl, "p", "", "Created: " + new Date(d.created_at).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }));
  note(detailsEl, "p", "", "Members: " + joinedN + " joined, " + waitingN + " waiting for approval");
}

/* ---------- Share the invite link (owner only) ---------- */
function shareText(room) { return 'Join my Campus Connect room "' + room.name + '": ' + shareLink; }
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (e) {
    const box = document.createElement("textarea");
    box.value = text;
    document.body.appendChild(box);
    box.select();
    const ok = document.execCommand("copy");
    box.remove();
    return ok;
  }
try { await navigator.clipboard.writeText(text); return true; } catch (e) {
  const box = document.createElement("textarea");
  box.value = text;
  document.body.appendChild(box);
  box.select();
  const ok = document.execCommand("copy");
  box.remove();
  return ok;
}
}
async function doCopy() {
  if (!shareLink) { say("The invite link is not ready yet. Try again.", false); return; }
  const copied = await copyText(shareLink);
  say(copied ? "✔ Link copied!" : "Copy this link: " + shareLink, copied);
}
function doWhatsApp() {
  const room = active();
  if (room && shareLink) window.open("https://wa.me/?text=" + encodeURIComponent(shareText(room)), "_blank");
}
function doMail() {
  const room = active();
  if (room && shareLink) {
    window.location.href = "mailto:?subject=" + encodeURIComponent("Join my room on Campus Connect") +
      "&body=" + encodeURIComponent(shareText(room));
  }
}
function doDownload() {
  const room = active();
  if (!room || !shareLink) return;
  const url = URL.createObjectURL(new Blob([shareText(room) + "\n"], { type: "text/plain" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "invite-" + room.name.replace(/[^a-z0-9]+/gi, "-") + ".txt";
  document.body.append(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}
[["link-btn", doCopy], ["created-copy", doCopy], ["c-copy", doCopy],
 ["wa-btn", doWhatsApp], ["c-wa", doWhatsApp],
 ["mail-btn", doMail], ["c-mail", doMail],
 ["dl-btn", doDownload], ["c-dl", doDownload]].forEach(function (p) {
  byId(p[0]).addEventListener("click", p[1]);
});

/* ---------- Open / close a room ---------- */
function setControls(joined, owner) {
  msgInput.disabled = sendBtn.disabled = aiBtn.disabled = attachBtn.disabled = !joined;
  shareBox.hidden = !(joined && owner);
  deleteBtn.hidden = !owner;
  detailsBtn.hidden = !joined;
  if (!joined) {
    memberCountEl.hidden = true;
    waitBanner.hidden = true;
    peopleTitle.textContent = "People in this room";
  }
}
function closeRoom() {
  activeId = null; extra = []; lastKey = ""; shareLink = ""; shareInput.value = ""; createdBox.hidden = true;
  byId("room-title").textContent = "No room selected";
  byId("room-subtitle").textContent = "Choose a room on the left or create a new one.";
  messagesEl.innerHTML = "";
  note(messagesEl, "p", "empty-hint", "Select a room to start chatting.");
  memberListEl.innerHTML = "";
  note(memberListEl, "p", "hint", "Open a room to see its members.");
  detailsEl.hidden = true;
  setControls(false, false);
  renderRooms();
}
async function openRoom(id) {
  activeId = id; extra = []; lastKey = ""; shareLink = ""; shareInput.value = "";
  detailsEl.hidden = true; createdBox.hidden = true; inviteMsg.textContent = "";
  const room = active();
  renderRooms();
  byId("room-title").textContent = room.name;
  byId("room-subtitle").textContent = room.topic ? "Topic: " + room.topic : "General discussion";
  const joined = room.status === "joined";
  setControls(joined, room.is_owner);
  if (!joined) {
    messagesEl.innerHTML = "";
    memberListEl.innerHTML = "";
    note(memberListEl, "p", "hint", "Members are visible after you join.");
    if (room.status === "requested") {
      note(messagesEl, "p", "empty-hint", "Your request was sent. You can chat as soon as the host accepts it.");
      return;
    }
    note(messagesEl, "p", "empty-hint", "You have been invited to this room.");
    note(messagesEl, "button", "btn", "Accept invitation").addEventListener("click", async function () {
      const r = await api("POST", "/rooms/" + id + "/accept");
      if (r.ok) { await loadRooms(); openRoom(id); }
    });
    note(messagesEl, "button", "btn", "Decline").addEventListener("click", async function () {
      await api("POST", "/rooms/" + id + "/leave");
      closeRoom(); loadRooms();
    });
    return;
  }
  await Promise.all([loadMessages(true), loadDetails()]);
  if (room.is_owner) {
    const l = await api("GET", "/rooms/" + id + "/invite-link");
    if (l.ok && id === activeId) {
  shareLink = l.data.link;
  shareInput.value = shareLink;

  console.log("BACKEND INVITATION LINK:", shareLink);
}
  }
  msgInput.focus();
}

/* ---------- Create (Generate Invite Link), delete, details ---------- */
byId("create-btn").addEventListener("click", async function () {
  const name = byId("room-name").value.trim();
  createMsg.style.color = "#f87171";
  createMsg.textContent = "";
  if (name.length < 3) { createMsg.textContent = "Room name must be at least 3 characters."; return; }
  const r = await api("POST", "/rooms", { name: name, topic: byId("room-topic").value.trim() || null });
  if (!r.ok) { createMsg.textContent = err(r, "Could not create the room."); return; }
  byId("room-name").value = ""; byId("room-topic").value = "";
  await loadRooms();
  await openRoom(r.data.id);
  createdLink.value = shareLink;
  createdBox.hidden = false;
  say("✔ Link generated successfully!", true);
});
deleteBtn.addEventListener("click", async function () {
  const room = active();
  if (!room || !window.confirm('Delete "' + room.name + '" and all its messages and files?')) return;
  const r = await api("DELETE", "/rooms/" + room.id);
  if (!r.ok) { window.alert(err(r, "Could not delete the room.")); return; }
  closeRoom();
  loadRooms();
});
detailsBtn.addEventListener("click", function () { detailsEl.hidden = !detailsEl.hidden; });

/* ---------- Send a message (@ai also asks the AI) ---------- */
async function askAi(room, question) {
  if (!question) {
    addExtra("Please type your question after @ai.");
    return;
  }

  const reply = addExtra("Thinking...");

  try {
    const answer = await PlatformChat.sendMessage(
      (room.topic ? "For the campus discussion topic " + room.topic + ", " : "") + question,
      room.name
    );

    const result = await api(
      "POST",
      "/rooms/" + room.id + "/ai-messages",
      { text: answer }
    );

    if (!result.ok) {
      throw new Error(err(result, "Could not save AI response."));
    }

    extra = extra.filter(function (x) {
      return x !== reply;
    });

    if (room.id === activeId) {
      await loadMessages(true);
    }

  } catch (e) {
    reply.text = e.message || "AI service is temporarily unavailable.";
    if (room.id === activeId) loadMessages(true);
  }
}

async function sendMessage() {
  const room = active();
  const text = msgInput.value.trim();
  if (!room || room.status !== "joined" || !text) return;
  msgInput.value = "";
  const r = await api("POST", "/rooms/" + room.id + "/messages", { text: text });
  if (!r.ok) { msgInput.value = text; addExtra(err(r, "Message not sent.")); return; }
  await loadMessages(true);
  if (text.toLowerCase().startsWith("@ai")) await askAi(room, text.slice(3).trim());
}
sendBtn.addEventListener("click", sendMessage);
msgInput.addEventListener("keydown", function (e) { if (e.key === "Enter") sendMessage(); });
aiBtn.addEventListener("click", function () { msgInput.value = "@ai "; msgInput.focus(); });

/* ---------- Start (handles ?join=CODE invite links) ---------- */
async function joinFromLink() {
  const code = new URLSearchParams(window.location.search).get("join");
  if (code) {
    localStorage.setItem("pendingJoin", code);
    window.history.replaceState({}, "", window.location.pathname);
  }
  const pending = localStorage.getItem("pendingJoin");
  if (!pending) return null;
  const r = await api("POST", "/rooms/join", { code: pending });
  if (r.status === 401) return null; // sent to login; the code is kept for after login
  localStorage.removeItem("pendingJoin");
  if (!r.ok) { createMsg.textContent = err(r, "That invite link is not valid."); return null; }
  return r.data.id;
}
(async function init() {
  const r = await App.request("GET", "/api/auth/me", undefined, { auth: true });
  if (r.status === 401) {
    const code = new URLSearchParams(window.location.search).get("join");
    if (code) localStorage.setItem("pendingJoin", code);
    App.goToLogin();
    return;
  }
  if (r.ok) me = r.data;
  const joinedId = await joinFromLink();
  await loadRooms();
  if (joinedId) openRoom(joinedId);
  setInterval(function () {
    if (document.hidden) return;
    tick++;
    if (tick % 3 === 0) {
      loadRooms();
      const a = active();
      if (a && a.is_owner) loadDetails();
    }
    loadMessages(false);
  }, 5000);
})();