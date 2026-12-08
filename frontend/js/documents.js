const uploadArea = document.getElementById("upload-area");
const fileInput = document.getElementById("file-input");
const docList = document.getElementById("doc-list");
const message = document.getElementById("upload-message");

const ALLOWED = ["pdf", "docx", "xlsx", "csv"];
const MAX_SIZE = 10 * 1024 * 1024; // 10 MB

// Documents are kept in this array for now.
// In Stage F10 this list will come from the backend instead.
let documents = [];

function formatSize(bytes) {
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

// Redraw the table from the documents array
function render() {
  docList.innerHTML = "";

  if (documents.length === 0) {
    const row = document.createElement("tr");
    row.className = "empty-row";
    row.innerHTML = '<td colspan="5">No documents uploaded yet.</td>';
    docList.appendChild(row);
    return;
  }

  documents.forEach(function (doc, index) {
    const row = document.createElement("tr");

    const name = document.createElement("td");
    name.textContent = doc.name; // textContent keeps file names safe
    const type = document.createElement("td");
    type.textContent = doc.type.toUpperCase();
    const size = document.createElement("td");
    size.textContent = formatSize(doc.size);

    const statusCell = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = "badge" + (doc.status === "Processed" ? " done" : "");
    badge.textContent = doc.status;
    statusCell.appendChild(badge);

    const actionCell = document.createElement("td");
    const removeBtn = document.createElement("button");
    removeBtn.className = "remove-btn";
    removeBtn.textContent = "Remove";
    removeBtn.addEventListener("click", function () {
      documents.splice(index, 1);
      render();
    });
    actionCell.appendChild(removeBtn);

    row.append(name, type, size, statusCell, actionCell);
    docList.appendChild(row);
  });
}

// Check the chosen files and add valid ones to the list
function handleFiles(files) {
  message.textContent = "";

  Array.from(files).forEach(function (file) {
    const ext = file.name.split(".").pop().toLowerCase();

    if (!ALLOWED.includes(ext)) {
      message.textContent = "'" + file.name + "' is not supported. Use PDF, DOCX, XLSX or CSV.";
      return;
    }
    if (file.size > MAX_SIZE) {
      message.textContent = "'" + file.name + "' is larger than 10 MB.";
      return;
    }

    const doc = { name: file.name, type: ext, size: file.size, status: "Uploaded" };
    documents.push(doc);
    render();

    // DEMO: pretend the backend finished processing after 2 seconds
    setTimeout(function () {
      doc.status = "Processed";
      render();
    }, 2000);
  });
}

// Click on the area opens the file chooser
uploadArea.addEventListener("click", function () {
  fileInput.click();
});
fileInput.addEventListener("change", function () {
  handleFiles(fileInput.files);
  fileInput.value = ""; // allows choosing the same file again
});

// Drag and drop
uploadArea.addEventListener("dragover", function (e) {
  e.preventDefault();
  uploadArea.classList.add("dragover");
});
uploadArea.addEventListener("dragleave", function () {
  uploadArea.classList.remove("dragover");
});
uploadArea.addEventListener("drop", function (e) {
  e.preventDefault();
  uploadArea.classList.remove("dragover");
  handleFiles(e.dataTransfer.files);
});

render();