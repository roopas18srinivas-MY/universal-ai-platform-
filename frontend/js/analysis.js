const chooseBtn = document.getElementById("choose-btn");
const sampleBtn = document.getElementById("sample-btn");
const csvInput = document.getElementById("csv-input");
const fileNameEl = document.getElementById("file-name");
const message = document.getElementById("message");
const results = document.getElementById("results");
const columnSelect = document.getElementById("column-select");
const statsDiv = document.getElementById("stats");

let rows = [];          // all data rows (array of objects)
let columns = [];       // column names
let numericColumns = []; // names of columns that contain numbers
let chart = null;       // current Chart.js object

// A small built-in dataset so you can test without a CSV file
const SAMPLE_CSV = `Student,Maths,Physics,Chemistry,Attendance
Anil,78,82,75,92
Bhavya,88,91,85,96
Charan,65,70,68,81
Deepa,92,89,94,98
Eshwar,55,60,58,72
Farah,81,77,83,90
Gopal,70,68,72,85
Harini,95,97,93,99
Imran,60,64,59,78
Jaya,84,80,86,94`;

function showError(text) {
  message.textContent = text;
}

// Find which columns contain only numbers
function findNumericColumns() {
  return columns.filter(function (col) {
    const values = rows.map(function (r) { return r[col]; })
                       .filter(function (v) { return v !== null && v !== ""; });
    return values.length > 0 && values.every(function (v) { return typeof v === "number"; });
  });
}

function showPreview() {
  const head = document.getElementById("preview-head");
  const body = document.getElementById("preview-body");
  head.innerHTML = "";
  body.innerHTML = "";

  const headRow = document.createElement("tr");
  columns.forEach(function (col) {
    const th = document.createElement("th");
    th.textContent = col;
    headRow.appendChild(th);
  });
  head.appendChild(headRow);

  rows.slice(0, 10).forEach(function (r) {
    const tr = document.createElement("tr");
    columns.forEach(function (col) {
      const td = document.createElement("td");
      td.textContent = r[col] === null ? "" : r[col];
      tr.appendChild(td);
    });
    body.appendChild(tr);
  });
}

function showColumnAnalysis(col) {
  const values = rows.map(function (r) { return r[col]; })
                     .filter(function (v) { return typeof v === "number"; });

  const sum = values.reduce(function (a, b) { return a + b; }, 0);
  const mean = sum / values.length;
  const min = Math.min.apply(null, values);
  const max = Math.max.apply(null, values);

  statsDiv.innerHTML = "";
  [["Count", values.length], ["Mean", mean.toFixed(2)], ["Min", min], ["Max", max]]
    .forEach(function (item) {
      const pill = document.createElement("div");
      pill.className = "stat-pill";
      pill.textContent = item[0];
      const strong = document.createElement("strong");
      strong.textContent = item[1];
      pill.appendChild(strong);
      statsDiv.appendChild(pill);
    });

  // Chart: first 30 values, labelled by row number
  const shown = values.slice(0, 30);
  if (chart) chart.destroy(); // remove the old chart first
  chart = new Chart(document.getElementById("chart"), {
    type: "bar",
    data: {
      labels: shown.map(function (v, i) { return "Row " + (i + 1); }),
      datasets: [{
        label: col,
        data: shown,
        backgroundColor: "#4f46e5"
      }]
    },
    options: { responsive: true, maintainAspectRatio: false }
  });
}

// Called after a CSV has been read
function loadData(parsed, name) {
  showError("");
  rows = parsed.data;
  columns = parsed.meta.fields || [];

  if (rows.length === 0 || columns.length === 0) {
    showError("The file looks empty or is not a valid CSV.");
    results.hidden = true;
    return;
  }

  numericColumns = findNumericColumns();
  fileNameEl.textContent = name;

  document.getElementById("row-count").textContent = rows.length;
  document.getElementById("col-count").textContent = columns.length;
  document.getElementById("num-count").textContent = numericColumns.length;

  showPreview();

  columnSelect.innerHTML = "";
  numericColumns.forEach(function (col) {
    const opt = document.createElement("option");
    opt.value = col;
    opt.textContent = col;
    columnSelect.appendChild(opt);
  });

  if (numericColumns.length > 0) {
    showColumnAnalysis(numericColumns[0]);
  } else {
    statsDiv.textContent = "This file has no numeric columns to analyse.";
    if (chart) chart.destroy();
  }

  results.hidden = false;
}

// ----- Events -----
chooseBtn.addEventListener("click", function () { csvInput.click(); });

csvInput.addEventListener("change", function () {
  const file = csvInput.files[0];
  if (!file) return;

  if (!file.name.toLowerCase().endsWith(".csv")) {
    showError("Please choose a .csv file.");
    return;
  }

  Papa.parse(file, {
    header: true,
    dynamicTyping: true,
    skipEmptyLines: true,
    complete: function (parsed) { loadData(parsed, file.name); }
  });
  csvInput.value = "";
});

sampleBtn.addEventListener("click", function () {
  const parsed = Papa.parse(SAMPLE_CSV, {
    header: true,
    dynamicTyping: true,
    skipEmptyLines: true
  });
  loadData(parsed, "sample-students.csv");
});

columnSelect.addEventListener("change", function () {
  showColumnAnalysis(columnSelect.value);
});