// IDs match chatbot.html exactly (browser ID lookups are case-sensitive).
const chatMessages = document.getElementById("messages");
const userInput = document.getElementById("user-input");
const sendButton = document.getElementById("send-btn");
const conversationSelect = document.getElementById("conversation-select");
const newChatButton = document.getElementById("new-chat-btn");

const MAX_MESSAGE_LENGTH = 8000;
const CHAT_TIMEOUT_MS = 75000;

let conversationId = null;
let sending = false;

userInput.maxLength = MAX_MESSAGE_LENGTH;

function addMessage(message, sender, sources) {
  const messageDiv = document.createElement("div");
  messageDiv.classList.add("msg", sender);

  const messageText = document.createElement("div");
  messageText.textContent = message;
  messageDiv.appendChild(messageText);

  if (sources) {
    const sourceText = document.createElement("small");
    sourceText.classList.add("sources");
    sourceText.textContent = "Sources: " + sources;
    messageDiv.appendChild(sourceText);
  }

  chatMessages.appendChild(messageDiv);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return messageDiv;
}

function showWelcome() {
  chatMessages.replaceChildren();
  addMessage(
    "Hello! Ask me anything about technology, science, education or your uploaded documents.",
    "bot"
  );
}

function showRequestError(result, fallback) {
  if (result.failure === "timeout") return "The request timed out. Please try again.";
  if (result.failure === "network") return "Cannot reach the server. Check that the backend is running.";
  return App.messageFrom(result.data) || fallback;
}

function toChatError(result) {
  if (result.failure === "timeout") return new ChatError("The AI took too long to respond. Please try again.", 504);
  if (result.failure === "network") return new ChatError("Cannot reach the server. Check that the backend is running.", 0);
  if (result.status === 401) return new ChatError("Session expired.", 401);
  if (result.status === 404) return new ChatError("Conversation not found. Please send your message again.", 404);
  if (result.status === 422) return new ChatError("Your message could not be processed. Try a shorter message.", 422);
  if (result.status === 503) {
    return new ChatError(App.messageFrom(result.data) || "The AI service is unavailable or not configured.", 503);
  }
  if (result.status === 502 || result.status === 504) {
    return new ChatError(App.messageFrom(result.data) || "The AI did not respond. Please try again.", result.status);
  }
  return new ChatError(App.messageFrom(result.data) || "Request failed (error " + result.status + ").", result.status);
}

class ChatError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function loadConversationList(selectedId) {
  const result = await App.request("GET", "/api/chatbot/conversations", undefined, { auth: true });
  if (result.status === 401) {
    App.goToLogin();
    return [];
  }
  if (!result.ok || !Array.isArray(result.data)) {
    addMessage(showRequestError(result, "Could not load conversation history."), "bot");
    return [];
  }

  const conversations = result.data;
  conversationSelect.replaceChildren();
  const newOption = document.createElement("option");
  newOption.value = "";
  newOption.textContent = "New conversation";
  conversationSelect.appendChild(newOption);

  conversations.forEach(function (conversation) {
    const option = document.createElement("option");
    option.value = String(conversation.id);
    option.textContent = conversation.title;
    conversationSelect.appendChild(option);
  });

  const targetId = selectedId === undefined
    ? (conversations.length ? conversations[0].id : null)
    : selectedId;
  conversationId = targetId === null ? null : Number(targetId);
  conversationSelect.value = conversationId === null ? "" : String(conversationId);
  return conversations;
}

async function loadConversation(id) {
  if (id === null) {
    showWelcome();
    return;
  }
  const result = await App.request(
    "GET",
    "/api/chatbot/conversations/" + id,
    undefined,
    { auth: true }
  );
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    addMessage(showRequestError(result, "Could not load this conversation."), "bot");
    return;
  }

  chatMessages.replaceChildren();
  result.data.messages.forEach(function (message) {
    if (message.role === "user") addMessage(message.content, "user");
    if (message.role === "assistant") addMessage(message.content, "bot");
  });
  if (result.data.messages.length === 0) showWelcome();
}

async function ensureConversation(firstMessage) {
  if (conversationId !== null) return conversationId;
  const result = await App.request(
    "POST",
    "/api/chatbot/conversations",
    { title: firstMessage.slice(0, 200) || "New conversation" },
    { auth: true }
  );
  if (!result.ok) throw toChatError(result);
  conversationId = result.data.id;

  const option = document.createElement("option");
  option.value = String(conversationId);
  option.textContent = result.data.title;
  conversationSelect.appendChild(option);
  conversationSelect.value = option.value;
  return conversationId;
}

async function getBotReply(userMessage) {
  const id = await ensureConversation(userMessage);
  const result = await App.request(
    "POST",
    "/api/chatbot/conversations/" + id + "/chat",
    { content: userMessage },
    { auth: true, timeout: CHAT_TIMEOUT_MS }
  );
  if (!result.ok) {
    if (result.status === 404) conversationId = null;
    throw toChatError(result);
  }
  const reply = result.data && result.data.assistant_message && result.data.assistant_message.content;
  if (!reply) throw new ChatError("The AI returned an empty reply. Please try again.", 502);
  return reply;
}

async function sendMessage() {
  if (sending) return;

  const message = userInput.value.trim();
  if (!message) return;
  if (message.length > MAX_MESSAGE_LENGTH) {
    addMessage("Your message is too long (maximum " + MAX_MESSAGE_LENGTH + " characters).", "bot");
    return;
  }

  sending = true;
  sendButton.disabled = true;
  conversationSelect.disabled = true;
  newChatButton.disabled = true;
  addMessage(message, "user");
  userInput.value = "";
  const thinkingMessage = addMessage("Thinking...", "thinking");

  try {
    const reply = await getBotReply(message);
    thinkingMessage.remove();
    addMessage(reply, "bot");
  } catch (error) {
    thinkingMessage.remove();
    if (error instanceof ChatError && error.status === 401) {
      App.goToLogin();
      return;
    }
    addMessage(
      error instanceof ChatError ? error.message : "Sorry, something went wrong. Please try again.",
      "bot"
    );
    console.error(error instanceof ChatError ? "Chat error, status " + error.status : "Unexpected chat error");
  } finally {
    sending = false;
    sendButton.disabled = false;
    conversationSelect.disabled = false;
    newChatButton.disabled = false;
    await loadConversationList(conversationId);
    userInput.focus();
  }
}

conversationSelect.addEventListener("change", async function () {
  conversationId = conversationSelect.value ? Number(conversationSelect.value) : null;
  await loadConversation(conversationId);
});

newChatButton.addEventListener("click", function () {
  conversationId = null;
  conversationSelect.value = "";
  showWelcome();
  userInput.focus();
});

sendButton.addEventListener("click", sendMessage);
userInput.addEventListener("keydown", function (event) {
  if (event.key === "Enter") sendMessage();
});

async function initializeChat() {
  showWelcome();
  const conversations = await loadConversationList();
  if (conversationId !== null && conversations.length) {
    await loadConversation(conversationId);
  }
}

initializeChat();
