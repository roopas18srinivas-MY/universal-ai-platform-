// Shared authenticated bridge to the existing conversation-based chatbot API.
(function () {
  let conversationId = null;
  const CHAT_TIMEOUT_MS = 75000;

  async function sendMessage(message, title) {
    const text = String(message || "").trim();
    if (!text) throw new Error("Enter a message before asking the assistant.");

    if (conversationId === null) {
      const created = await App.request(
        "POST",
        "/api/chatbot/conversations",
        { title: title || "Voice conversation" },
        { auth: true }
      );
      if (!created.ok) throw requestError(created);
      conversationId = created.data.id;
    }

    const response = await App.request(
      "POST",
      "/api/chatbot/conversations/" + conversationId + "/chat",
      { content: text },
      { auth: true, timeout: CHAT_TIMEOUT_MS }
    );
    if (!response.ok) {
      if (response.status === 404) conversationId = null;
      throw requestError(response);
    }

    const answer =
      response.data &&
      response.data.assistant_message &&
      response.data.assistant_message.content;
    if (!answer) throw new Error("The assistant returned an empty response.");
    return answer;
  }

  function requestError(response) {
    if (response.failure === "timeout") {
      return new Error("The assistant took too long to respond. Please try again.");
    }
    if (response.failure === "network") {
      return new Error("Cannot reach the server. Check that the backend is running.");
    }
    if (response.status === 401) {
      App.goToLogin();
      return new Error("Your session has expired.");
    }
    if (response.status === 503) {
      return new Error(
        App.messageFrom(response.data) ||
        "The AI provider is unavailable or not configured."
      );
    }
    return new Error(
      App.messageFrom(response.data) ||
      "The assistant request failed (error " + response.status + ")."
    );
  }

  window.PlatformChat = { sendMessage: sendMessage };
})();
