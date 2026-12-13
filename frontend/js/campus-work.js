/* My campus work: personal tracker. Needs session.js loaded first (App.request). */
(function () {
  const $ = function (id) { return document.getElementById(id); };
  const titleInput = $("work-title"), dueInput = $("work-due"), notesInput = $("work-notes");
  const addBtn = $("work-add-btn"), statusEl = $("work-status");
  const lists = { pending: $("work-pending"), dates: $("work-dates"), done: $("work-done") };
  let items = [], editingId = null, category = "Assignment", priority = "Medium";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button"; cancelBtn.className = "btn"; cancelBtn.textContent = "Cancel"; cancelBtn.hidden = true;
  addBtn.before(cancelBtn);

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function setStatus(text, ok) { statusEl.style.color = ok ? "#4ade80" : "#f87171"; statusEl.textContent = text; }
  function today() {
    const d = new Date();
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }
  function fmt(v) {
    const p = v.split("-");
    return new Date(+p[0], +p[1] - 1, +p[2]).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
  }
  async function api(method, path, body) {
    const r = await App.request(method, path, body, { auth: true });
    if (r.status === 401) App.goToLogin();
    return r;
  }
  function pick(attr, value) {
    document.querySelectorAll("[" + attr + "]").forEach(function (b) { b.classList.toggle("on", b.getAttribute(attr) === value); });
  }
  document.querySelectorAll("[data-cat]").forEach(function (b) {
    b.addEventListener("click", function () { category = b.dataset.cat; pick("data-cat", category); });
  });
  document.querySelectorAll("[data-pri]").forEach(function (b) {
    b.addEventListener("click", function () { priority = b.dataset.pri; pick("data-pri", priority); });
  });

  function resetForm() {
    editingId = null; category = "Assignment"; priority = "Medium";
    titleInput.value = ""; dueInput.value = ""; notesInput.value = "";
    pick("data-cat", category); pick("data-pri", priority);
    addBtn.textContent = "Add to my list"; cancelBtn.hidden = true;
  }
  function startEdit(item) {
    editingId = item.id; category = item.category; priority = item.priority;
    titleInput.value = item.title; dueInput.value = item.due_date || ""; notesInput.value = item.notes || "";
    pick("data-cat", category); pick("data-pri", priority);
    addBtn.textContent = "Save changes"; cancelBtn.hidden = false;
    setStatus("Editing: change the details, then Save changes.", true);
    titleInput.scrollIntoView({ behavior: "smooth", block: "center" });
    titleInput.focus();
  }
  function closeMenus() { document.querySelectorAll(".w-pop").forEach(function (p) { p.hidden = true; }); }
  document.addEventListener("click", closeMenus);

  function buildRow(item) {
    const row = el("div", "w-row" + (item.is_done ? " is-done" : ""));
    const main = el("div", "w-main");
    const late = !item.is_done && item.due_date && item.due_date < today();
    main.append(el("strong", "", item.title), el("small", late ? "late" : "", item.category + (late ? " · Overdue" : "")));
    if (item.notes) main.append(el("small", "", item.notes));

    const pri = el("span", "w-pri p-" + (item.is_done ? "Done" : item.priority));
    pri.append(el("i"), document.createTextNode(item.is_done ? "Completed" : item.priority));

    const menu = el("div", "w-menu");
    const dots = el("button", "w-dots", "⋯"); dots.type = "button";
    const pop = el("div", "w-pop"); pop.hidden = true;
    [[item.is_done ? "Mark pending" : "Mark done", function () { toggle(item); }],
     ["Edit", function () { startEdit(item); }],
     ["Delete", function () { remove(item); }]].forEach(function (a) {
      const b = el("button", "", a[0]); b.type = "button"; b.addEventListener("click", a[1]); pop.append(b);
    });
    dots.addEventListener("click", function (e) {
      e.stopPropagation(); const wasOpen = !pop.hidden; closeMenus(); pop.hidden = wasOpen;
    });
    menu.append(dots, pop);

    row.append(main, el("span", "w-date", item.due_date ? fmt(item.due_date) : "No date"), pri, menu);
    return row;
  }
  function fill(box, list, empty) {
    box.innerHTML = "";
    if (!list.length) { box.append(el("p", "hint", empty)); return; }
    list.forEach(function (i) { box.append(buildRow(i)); });
  }
  function render() {
    fill(lists.pending, items.filter(function (i) { return !i.is_done && i.category !== "Important date"; }), "Nothing pending. Add your first task above.");
    fill(lists.dates, items.filter(function (i) { return !i.is_done && i.category === "Important date"; }), "No important dates saved yet.");
    fill(lists.done, items.filter(function (i) { return i.is_done; }), "Finished items will show here.");
  }
  async function load() {
    const r = await api("GET", "/api/campus/work");
    if (!r.ok) { setStatus(App.messageFrom(r.data) || "Could not load your work list.", false); return; }
    items = r.data || []; render();
  }
  async function submit() {
    const title = titleInput.value.trim();
    if (!title) { setStatus("Enter what you need to do.", false); return; }
    const payload = { title: title, category: category, priority: priority, due_date: dueInput.value || null, notes: notesInput.value.trim() || null };
    const editing = editingId !== null;
    const r = editing ? await api("PUT", "/api/campus/work/" + editingId, payload) : await api("POST", "/api/campus/work", payload);
    if (!r.ok) { setStatus(App.messageFrom(r.data) || "Could not save this item.", false); return; }
    resetForm(); setStatus(editing ? "Changes saved." : "Added to your list.", true); await load();
  }
  async function toggle(item) {
    const r = await api("PUT", "/api/campus/work/" + item.id, { is_done: !item.is_done });
    if (!r.ok) { setStatus(App.messageFrom(r.data) || "Could not update this item.", false); return; }
    setStatus("", true); await load();
  }
  async function remove(item) {
    if (!window.confirm('Delete "' + item.title + '"?')) return;
    const r = await api("DELETE", "/api/campus/work/" + item.id);
    if (!r.ok) { setStatus(App.messageFrom(r.data) || "Could not delete this item.", false); return; }
    if (editingId === item.id) resetForm();
    setStatus("Deleted.", true); await load();
  }

  addBtn.addEventListener("click", submit);
  cancelBtn.addEventListener("click", function () { resetForm(); setStatus("", true); });
  titleInput.addEventListener("keydown", function (e) { if (e.key === "Enter") submit(); });
  load();
})();