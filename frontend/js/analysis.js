const chooseBtn = document.getElementById("choose-btn");
const sampleBtn = document.getElementById("sample-btn");
const csvInput = document.getElementById("csv-input");
const fileNameEl = document.getElementById("file-name");
const message = document.getElementById("message");
const results = document.getElementById("results");
const columnSelect = document.getElementById("column-select");
const chartTypeSelect = document.getElementById("chart-type");
const secondColumnSelect = document.getElementById("second-column-select");
const secondColumnWrap = document.getElementById("second-column-wrap");
const statsDiv = document.getElementById("stats");
const datasetList = document.getElementById("dataset-list");
const MAX_FILE_SIZE = 20 * 1024 * 1024;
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

let activeDatasetId = null;
let currentAnalysis = null;
let chart = null;

function showError(text) {
  message.textContent = text;
}

function formatValue(value) {
  if (value === null || value === undefined) return "N/A";
  if (typeof value === "number") return Number(value.toPrecision(6)).toString();
  if (Array.isArray(value)) return value.length ? value.join(", ") : "No repeated mode";
  return String(value);
}

async function request(method, path, body, isFormData) {
  const session = window.App && window.App.getSession();
  if (!session) {
    if (window.App) window.App.goToLogin();
    throw new Error("Please sign in again.");
  }

  const headers = { Authorization: "Bearer " + session.access_token };
  if (body !== undefined && !isFormData) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(window.App.API_BASE + path, {
      method: method,
      headers: headers,
      body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body)
    });
  } catch (error) {
    throw new Error("The analysis service could not be reached.");
  }

  let data = null;
  try {
    data = response.status === 204 ? null : await response.json();
  } catch (error) {
    data = null;
  }
  if (!response.ok) {
    throw new Error(
      (window.App && window.App.messageFrom(data)) ||
      "The analysis request failed (" + response.status + ")."
    );
  }
  return data;
}

function renderDatasetList(datasets) {
  datasetList.replaceChildren();
  if (!datasets.length) {
    const empty = document.createElement("span");
    empty.className = "file-name";
    empty.textContent = "No datasets uploaded yet.";
    datasetList.appendChild(empty);
    return;
  }

  datasets.forEach(function (dataset) {
    const openButton = document.createElement("button");
    openButton.className = "btn secondary";
    openButton.type = "button";
    openButton.textContent = dataset.filename + " (" + dataset.row_count + " rows)";
    openButton.addEventListener("click", function () {
      loadDataset(dataset.id);
    });

    const deleteButton = document.createElement("button");
    deleteButton.className = "btn secondary";
    deleteButton.type = "button";
    deleteButton.textContent = "Delete";
    deleteButton.setAttribute("aria-label", "Delete " + dataset.filename);
    deleteButton.addEventListener("click", function () {
      deleteDataset(dataset.id);
    });
    datasetList.append(openButton, deleteButton);
  });
}

async function refreshDatasets(selectFirst) {
  const datasets = await request("GET", "/api/analysis/datasets");
  renderDatasetList(datasets);
  if (selectFirst && datasets.length) {
    await loadDataset(datasets[0].id);
  }
}

async function uploadDataset(file) {
  const extension = file.name.split(".").pop().toLowerCase();
  if (extension !== "csv" && extension !== "xlsx") {
    showError("Please choose a CSV or XLSX file.");
    return;
  }
  if (file.size > MAX_FILE_SIZE) {
    showError("The dataset is larger than 20 MB.");
    return;
  }

  showError("Uploading and analyzing dataset...");
  const form = new FormData();
  form.append("file", file);
  try {
    const dataset = await request(
      "POST",
      "/api/analysis/datasets",
      form,
      true
    );
    fileNameEl.textContent = dataset.filename;
    await refreshDatasets(false);
    await loadDataset(dataset.id);
    showError("");
  } catch (error) {
    showError(error.message);
  }
}

function renderPreview(preview) {
  const head = document.getElementById("preview-head");
  const body = document.getElementById("preview-body");
  head.replaceChildren();
  body.replaceChildren();

  const headRow = document.createElement("tr");
  preview.columns.forEach(function (column) {
    const cell = document.createElement("th");
    cell.textContent = column;
    headRow.appendChild(cell);
  });
  head.appendChild(headRow);

  preview.rows.forEach(function (row) {
    const tr = document.createElement("tr");
    preview.columns.forEach(function (column) {
      const td = document.createElement("td");
      td.textContent = row[column] === null ? "" : formatValue(row[column]);
      tr.appendChild(td);
    });
    body.appendChild(tr);
  });
}

function renderInsights(insights) {
  const list = document.getElementById("insights");
  list.replaceChildren();
  insights.forEach(function (insight) {
    const item = document.createElement("li");
    item.textContent = insight;
    list.appendChild(item);
  });
}

function populateColumnSelectors() {
  columnSelect.replaceChildren();
  secondColumnSelect.replaceChildren();
  currentAnalysis.columns.forEach(function (column) {
    const option = document.createElement("option");
    option.value = column.name;
    option.textContent = column.name + " (" + column.data_type + ")";
    columnSelect.appendChild(option);
  });
  currentAnalysis.numerical_columns.forEach(function (name) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    secondColumnSelect.appendChild(option);
  });
  const firstNumeric = currentAnalysis.numerical_columns[0];
  if (firstNumeric) columnSelect.value = firstNumeric;
}

function renderColumnStatistics() {
  const column = currentAnalysis.columns.find(function (item) {
    return item.name === columnSelect.value;
  });
  statsDiv.replaceChildren();
  if (!column) return;

  const stats = column.numeric_statistics;
  const values = stats ? [
    ["Count", stats.count],
    ["Mean", stats.mean],
    ["Median", stats.median],
    ["Mode", stats.mode],
    ["Minimum", stats.minimum],
    ["Maximum", stats.maximum],
    ["Std. deviation", stats.standard_deviation],
    ["Potential outliers", stats.outlier_count]
  ] : [
    ["Non-missing", currentAnalysis.row_count - column.missing_values],
    ["Top value", column.distribution[0] && column.distribution[0].value],
    ["Top count", column.distribution[0] && column.distribution[0].count]
  ];
  values.push(
    ["Missing", column.missing_values],
    ["Unique", column.unique_values],
    ["Invalid", column.invalid_values]
  );

  values.forEach(function (entry) {
    const pill = document.createElement("div");
    pill.className = "stat-pill";
    pill.appendChild(document.createTextNode(entry[0]));
    const strong = document.createElement("strong");
    strong.textContent = formatValue(entry[1]);
    pill.appendChild(strong);
    statsDiv.appendChild(pill);
  });
}

function renderHeatmap(chartData) {
  const view = document.getElementById("correlation-view");
  const canvasBox = document.querySelector(".chart-box");
  view.replaceChildren();
  const table = document.createElement("table");
  table.className = "data-table";
  const head = document.createElement("thead");
  const headRow = document.createElement("tr");
  const corner = document.createElement("th");
  corner.textContent = "Column";
  headRow.appendChild(corner);
  chartData.labels.forEach(function (label) {
    const th = document.createElement("th");
    th.textContent = label;
    headRow.appendChild(th);
  });
  head.appendChild(headRow);
  table.appendChild(head);

  const body = document.createElement("tbody");
  chartData.matrix.forEach(function (values, rowIndex) {
    const row = document.createElement("tr");
    const label = document.createElement("th");
    label.textContent = chartData.labels[rowIndex];
    row.appendChild(label);
    values.forEach(function (value) {
      const cell = document.createElement("td");
      cell.textContent = value === null ? "N/A" : value.toFixed(2);
      if (value !== null) {
        const strength = Math.min(Math.abs(value), 1);
        const alpha = (0.12 + strength * 0.55).toFixed(2);
        cell.style.backgroundColor = value >= 0
          ? "rgba(79, 70, 229, " + alpha + ")"
          : "rgba(220, 38, 38, " + alpha + ")";
      }
      row.appendChild(cell);
    });
    body.appendChild(row);
  });
  table.appendChild(body);
  view.appendChild(table);
  view.hidden = false;
  canvasBox.hidden = true;
  if (chart) {
    chart.destroy();
    chart = null;
  }
}

function renderChart(chartData) {
  const view = document.getElementById("correlation-view");
  const canvasBox = document.querySelector(".chart-box");
  view.hidden = true;
  canvasBox.hidden = false;
  view.replaceChildren();
  if (chart) chart.destroy();

  const chartType = chartData.chart_type === "histogram"
    ? "bar"
    : chartData.chart_type;
  const datasets = chartData.datasets.map(function (dataset) {
    const output = {
      label: dataset.label,
      data: dataset.data,
      backgroundColor: chartType === "pie"
        ? ["#4f46e5", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#14b8a6", "#f97316", "#9ca3af"]
        : "rgba(79, 70, 229, 0.72)",
      borderColor: "#4f46e5"
    };
    if (chartType === "line") output.fill = false;
    return output;
  });

  chart = new Chart(document.getElementById("chart"), {
    type: chartType,
    data: { labels: chartData.labels, datasets: datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      parsing: chartType !== "scatter",
      scales: chartType === "pie" ? {} : {
        x: { title: { display: true, text: chartData.x_label } },
        y: { title: { display: true, text: chartData.y_label } }
      }
    }
  });
}

async function updateChart() {
  if (!activeDatasetId || !currentAnalysis) return;
  const chartType = chartTypeSelect.value;
  secondColumnWrap.hidden = chartType !== "scatter";
  const query = new URLSearchParams({ chart_type: chartType });
  if (chartType !== "heatmap") query.set("column", columnSelect.value);
  if (chartType === "scatter") {
    query.set("second_column", secondColumnSelect.value);
  }
  try {
    const chartData = await request(
      "GET",
      "/api/analysis/datasets/" + activeDatasetId + "/charts?" + query.toString()
    );
    if (chartType === "heatmap") renderHeatmap(chartData);
    else renderChart(chartData);
  } catch (error) {
    showError(error.message);
  }
}

async function loadDataset(datasetId) {
  showError("Loading dataset analysis...");
  try {
    const [dataset, preview, analysis, insights] = await Promise.all([
      request("GET", "/api/analysis/datasets/" + datasetId),
      request("GET", "/api/analysis/datasets/" + datasetId + "/preview?limit=10"),
      request("GET", "/api/analysis/datasets/" + datasetId + "/analysis"),
      request("GET", "/api/analysis/datasets/" + datasetId + "/insights")
    ]);
    activeDatasetId = dataset.id;
    currentAnalysis = analysis;
    fileNameEl.textContent = dataset.filename;
    document.getElementById("row-count").textContent = analysis.row_count;
    document.getElementById("col-count").textContent = analysis.column_count;
    document.getElementById("num-count").textContent = analysis.numerical_columns.length;
    renderPreview(preview);
    renderInsights(insights.insights);
    populateColumnSelectors();
    renderColumnStatistics();
    results.hidden = false;
    document.getElementById("answer").textContent = "";
    await updateChart();
    showError("");
  } catch (error) {
    showError(error.message);
  }
}

async function deleteDataset(datasetId) {
  const selected = datasetId === activeDatasetId;
  try {
    await request("DELETE", "/api/analysis/datasets/" + datasetId);
    if (selected) {
      activeDatasetId = null;
      currentAnalysis = null;
      results.hidden = true;
      if (chart) {
        chart.destroy();
        chart = null;
      }
    }
    await refreshDatasets(!selected);
  } catch (error) {
    showError(error.message);
  }
}

async function askQuestion() {
  if (!activeDatasetId) return;
  const input = document.getElementById("dataset-question");
  const answer = document.getElementById("answer");
  const question = input.value.trim();
  if (question.length < 3) {
    answer.textContent = "Enter a question with at least 3 characters.";
    return;
  }
  answer.textContent = "Analyzing the computed dataset summary...";
  document.getElementById("ask-btn").disabled = true;
  try {
    const result = await request(
      "POST",
      "/api/analysis/datasets/" + activeDatasetId + "/questions",
      { question: question }
    );
    answer.textContent = result.answer;
  } catch (error) {
    answer.textContent = error.message;
  } finally {
    document.getElementById("ask-btn").disabled = false;
  }
}

chooseBtn.addEventListener("click", function () {
  csvInput.click();
});
csvInput.addEventListener("change", function () {
  const file = csvInput.files[0];
  if (file) uploadDataset(file);
  csvInput.value = "";
});
sampleBtn.addEventListener("click", function () {
  const sample = new File(
    [SAMPLE_CSV],
    "sample-students.csv",
    { type: "text/csv" }
  );
  uploadDataset(sample);
});
columnSelect.addEventListener("change", function () {
  renderColumnStatistics();
  updateChart();
});
chartTypeSelect.addEventListener("change", updateChart);
secondColumnSelect.addEventListener("change", updateChart);
document.getElementById("ask-btn").addEventListener("click", askQuestion);
document.getElementById("dataset-question").addEventListener("keydown", function (event) {
  if (event.key === "Enter") askQuestion();
});

refreshDatasets(true).catch(function (error) {
  showError(error.message);
});
