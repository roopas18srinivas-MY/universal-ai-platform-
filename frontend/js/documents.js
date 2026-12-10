const uploadArea = document.getElementById("upload-area");
const fileInput = document.getElementById("file-input");
const docList = document.getElementById("doc-list");
const message = document.getElementById("upload-message");
const graphOutput = document.getElementById("graph-output");
const textOutput = document.getElementById("document-text");
const ALLOWED = ["pdf", "txt", "docx", "xlsx", "csv"];

let documents = [];

function formatSize(bytes) {
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function fileType(doc) {
  const filename = doc.filename || "";
  const extension = filename.split(".").pop();
  return extension ? extension.toUpperCase() : "FILE";
}

function makeButton(label, className, handler) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  button.textContent = label;
  button.addEventListener("click", handler);
  return button;
}

function render() {
  docList.replaceChildren();
  if (documents.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 5;
    cell.className = "empty-row";
    cell.textContent = "No documents uploaded yet.";
    row.appendChild(cell);
    docList.appendChild(row);
    return;
  }

  documents.forEach(function (doc) {
    const row = document.createElement("tr");
    const name = document.createElement("td");
    name.textContent = doc.filename;
    const type = document.createElement("td");
    type.textContent = fileType(doc);
    const size = document.createElement("td");
    size.textContent = formatSize(doc.size_bytes);

    const statusCell = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = "badge" + (doc.status === "processed" ? " done" : "");
    badge.textContent = doc.status;
    if (doc.processing_error) badge.title = doc.processing_error;
    statusCell.appendChild(badge);

    const actions = document.createElement("td");
    const actionGroup = document.createElement("div");
    actionGroup.className = "doc-actions";
    if (doc.status !== "processed") {
      actionGroup.appendChild(makeButton(
        "Process",
        "btn secondary",
        function () { processDocument(doc.id, false); }
      ));
    } else {
      actionGroup.appendChild(makeButton(
        "View text",
        "btn secondary",
        function () { viewText(doc); }
      ));
      actionGroup.appendChild(makeButton(
        "Graph",
        "btn secondary",
        function () { generateGraph(doc); }
      ));
    }
    actionGroup.appendChild(makeButton(
      "Download",
      "btn secondary",
      function () { downloadDocument(doc); }
    ));
    actionGroup.appendChild(makeButton(
      "Delete",
      "remove-btn",
      function () { deleteDocument(doc); }
    ));
    actions.appendChild(actionGroup);

    row.append(name, type, size, statusCell, actions);
    docList.appendChild(row);
  });
}

function showUploadMessage(text, ok) {
  message.style.color = ok ? "#065f46" : "#dc2626";
  message.textContent = text;
}

function requestError(result, fallback) {
  if (result.failure === "timeout") return "The request timed out. Please try again.";
  if (result.failure === "network") return "Could not reach the server. Check that the backend is running.";
  return App.messageFrom(result.data) || fallback;
}

async function loadDocuments() {
  const result = await App.request("GET", "/api/documents", undefined, { auth: true });
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok || !Array.isArray(result.data)) {
    showUploadMessage(requestError(result, "Could not load your documents."), false);
    return;
  }
  documents = result.data;
  render();
}

async function processDocument(documentId, uploadedNow) {
  if (uploadedNow) showUploadMessage("Upload complete. Processing document...", true);
  const result = await App.request(
    "POST",
    "/api/documents/" + documentId + "/process",
    undefined,
    { auth: true, timeout: 60000 }
  );
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showUploadMessage(requestError(result, "Document processing failed."), false);
  } else if (uploadedNow) {
    showUploadMessage("Document uploaded and processed.", true);
  } else {
    showUploadMessage("Document processing complete.", true);
  }
  await loadDocuments();
}

async function uploadFile(file) {
  const extension = file.name.split(".").pop().toLowerCase();
  if (!ALLOWED.includes(extension)) {
    showUploadMessage("'" + file.name + "' is not supported. Use PDF, TXT, DOCX, XLSX or CSV.", false);
    return;
  }
  if (file.size === 0) {
    showUploadMessage("'" + file.name + "' is empty.", false);
    return;
  }

  const data = new FormData();
  data.append("file", file);
  showUploadMessage("Uploading " + file.name + "...", true);
  const result = await App.request("POST", "/api/documents", data, {
    auth: true,
    timeout: 60000,
  });
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok || !result.data || !result.data.id) {
    showUploadMessage(requestError(result, "Upload failed."), false);
    return;
  }

  await loadDocuments();
  await processDocument(result.data.id, true);
}

async function handleFiles(files) {
  for (const file of Array.from(files)) {
    await uploadFile(file);
  }
  fileInput.value = "";
}

async function viewText(doc) {
  const result = await App.request(
    "GET",
    "/api/documents/" + doc.id + "/text",
    undefined,
    { auth: true }
  );
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showUploadMessage(requestError(result, "Could not retrieve extracted text."), false);
    return;
  }
  textOutput.textContent = "Document: " + doc.filename + "\n\n" + result.data.text;
  textOutput.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function downloadDocument(doc) {
  const result = await App.download("/api/documents/" + doc.id + "/download");
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showUploadMessage(requestError(result, "Could not download this document."), false);
    return;
  }

  const objectUrl = URL.createObjectURL(result.blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = doc.filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(function () { URL.revokeObjectURL(objectUrl); }, 1000);
}

async function deleteDocument(doc) {
  if (!confirm("Delete \"" + doc.filename + "\"? This cannot be undone.")) return;
  const result = await App.request(
    "DELETE",
    "/api/documents/" + doc.id,
    undefined,
    { auth: true }
  );
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showUploadMessage(requestError(result, "Could not delete this document."), false);
    return;
  }
  showUploadMessage("Document deleted.", true);
  await loadDocuments();
}

function appendList(parent, title, values, formatValue) {
  const heading = document.createElement("h4");
  heading.textContent = title;
  parent.appendChild(heading);
  if (!values.length) {
    const empty = document.createElement("p");
    empty.textContent = "None.";
    parent.appendChild(empty);
    return;
  }

  const list = document.createElement("ul");
  values.slice(0, 20).forEach(function (value) {
    const item = document.createElement("li");
    item.textContent = formatValue(value);
    if (value.source_text) item.title = value.source_text;
    list.appendChild(item);
  });
  parent.appendChild(list);
  if (values.length > 20) {
    const remainder = document.createElement("p");
    remainder.textContent = (values.length - 20) + " more not shown.";
    parent.appendChild(remainder);
  }
}

function renderGraph(graph, doc) {
  graphOutput.replaceChildren();
  graphOutput.classList.remove("empty");
  const heading = document.createElement("strong");
  heading.textContent = "Knowledge Graph: " + doc.filename;
  const summary = document.createElement("p");
  summary.textContent = graph.nodes.length + " entities · " + graph.edges.length + " relationships";
  graphOutput.append(heading, summary);

  const nodeNames = new Map(graph.nodes.map(function (node) {
    return [node.id, node.label];
  }));
  appendList(graphOutput, "Entities", graph.nodes, function (node) {
    return node.label + " (" + node.type + ")";
  });
  appendList(graphOutput, "Relationships", graph.edges, function (edge) {
    return (nodeNames.get(edge.source) || edge.source) + " — " + edge.relationship +
      " → " + (nodeNames.get(edge.target) || edge.target) + ": " + edge.description;
  });
}

async function generateGraph(doc) {
  showUploadMessage("Generating the knowledge graph...", true);
  const result = await App.request(
    "POST",
    "/api/documents/" + doc.id + "/knowledge-graph",
    {},
    { auth: true, timeout: 60000 }
  );
  if (result.status === 401) {
    App.goToLogin();
    return;
  }
  if (!result.ok) {
    showUploadMessage(requestError(result, "Could not generate the knowledge graph."), false);
    return;
  }
  renderGraph(result.data, doc);
  showUploadMessage("Knowledge graph ready.", true);
  graphOutput.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

uploadArea.addEventListener("click", function () {
  fileInput.click();
});
fileInput.addEventListener("change", function () {
  handleFiles(fileInput.files);
});
uploadArea.addEventListener("dragover", function (event) {
  event.preventDefault();
  uploadArea.classList.add("dragover");
});
uploadArea.addEventListener("dragleave", function () {
  uploadArea.classList.remove("dragover");
});
uploadArea.addEventListener("drop", function (event) {
  event.preventDefault();
  uploadArea.classList.remove("dragover");
  handleFiles(event.dataTransfer.files);
});

render();
loadDocuments();
