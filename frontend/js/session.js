// Shared by every page. Holds the API address, the saved login session,
// and the login check. Frontend checks are a convenience only: the backend
// verifies the token on every protected request and stays authoritative.
(function () {
  // Same machine as the page, so it also works when opened by LAN IP.
const API_BASE = "http://127.0.0.1:8000";
  const PUBLIC_PAGES = ["login.html", "register.html"];

  function getSession() {
    try {
      const s = JSON.parse(localStorage.getItem("session"));
      if (!s || !s.access_token) return null;
      if (s.expires_at && Date.now() >= s.expires_at) return null;
      return s;
    } catch (err) {
      return null;
    }
  }

  function saveSession(email, tokenData) {
    const expiresIn = Number(tokenData.expires_in) || 0;
    localStorage.setItem("session", JSON.stringify({
      email: email,
      access_token: tokenData.access_token,
      token_type: tokenData.token_type || "bearer",
      expires_in: expiresIn,
      expires_at: Date.now() + expiresIn * 1000,
    }));
  }

  function clearSession() {
    localStorage.removeItem("session");
  }

function goToLogin() {
  const code = new URLSearchParams(window.location.search).get("join");

  if (code) {
    localStorage.setItem("pendingJoin", code);
  }

  clearSession();
  window.location.href = "login.html";
}

  // Message text sent by the backend ({"error": "..."} or {"detail": "..."}).
  function messageFrom(data) {
    if (!data) return "";
    if (typeof data.error === "string") return data.error;
    if (typeof data.detail === "string") return data.detail;
    return "";
  }

  // Calls the backend. Never throws. Resolves to:
  // { ok, status, data, failure }  where failure is "", "network" or "timeout".
  // Pass { auth: true } to send the saved token as a Bearer header.
  async function request(method, path, body, options) {
    const opts = options || {};
    const headers = {};
    const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
    if (body !== undefined && !isFormData) headers["Content-Type"] = "application/json";

    if (opts.auth) {
      const session = getSession();
      if (!session) return { ok: false, status: 401, data: null, failure: "" };
      headers["Authorization"] = "Bearer " + session.access_token;
    }

    const controller = new AbortController();
    const timer = setTimeout(function () { controller.abort(); }, opts.timeout || 15000);

    try {
      const response = await fetch(API_BASE + path, {
        method: method,
        headers: headers,
        body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
        signal: controller.signal,
      });
      let data = null;
      try {
        if (response.status !== 204) data = await response.json();
      } catch (err) {
        data = null;
      }
      return { ok: response.ok, status: response.status, data: data, failure: "" };
    } catch (err) {
      const timedOut = err && err.name === "AbortError";
      return { ok: false, status: 0, data: null, failure: timedOut ? "timeout" : "network" };
    } finally {
      clearTimeout(timer);
    }
  }

  async function download(path) {
    const session = getSession();
    if (!session) return { ok: false, status: 401, data: null, blob: null };

    const controller = new AbortController();
    const timer = setTimeout(function () { controller.abort(); }, 30000);
    try {
      const response = await fetch(API_BASE + path, {
        headers: { "Authorization": "Bearer " + session.access_token },
        signal: controller.signal,
      });
      if (!response.ok) {
        let data = null;
        try { data = await response.json(); } catch (err) { data = null; }
        return { ok: false, status: response.status, data: data, blob: null };
      }
      return { ok: true, status: response.status, data: null, blob: await response.blob() };
    } catch (err) {
      return { ok: false, status: 0, data: null, blob: null };
    } finally {
      clearTimeout(timer);
    }
  }

  window.App = {
    API_BASE: API_BASE,
    getSession: getSession,
    saveSession: saveSession,
    clearSession: clearSession,
    goToLogin: goToLogin,
    messageFrom: messageFrom,
    request: request,
    download: download,
  };

  // Login check for every page except login and register.
  const page = window.location.pathname.split("/").pop();
  if (PUBLIC_PAGES.indexOf(page) === -1) {
    if (!getSession()) {
      goToLogin();
    } else {
      // Ask the backend whether the token is really valid. Only a 401 logs
      // the user out; if the backend is down we leave them on the page.
      request("GET", "/api/auth/me", undefined, { auth: true }).then(function (r) {
        if (r.status === 401) goToLogin();
      });
    }
  }
})();