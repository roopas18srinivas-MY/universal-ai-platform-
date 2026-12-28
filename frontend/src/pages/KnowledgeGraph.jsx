import { useCallback, useEffect, useState } from "react";
import axios from "axios";
import {
  ReactFlow, ReactFlowProvider, MiniMap, Background, useReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

// ---- CONFIG: change these if your backend paths differ ----
const API = "http://localhost:8000";
const PATHS = {
  list: "/api/documents",                      // GET -> list of documents
  upload: "/api/documents",                    // POST multipart, field name "file"
  process: (id) => `/api/documents/${id}/process`,
  chunks: (id) => `/api/documents/${id}/chunks`,
};
// -----------------------------------------------------------

const STOP = new Set(
  "the a an and or of to in on for with is are was were be been this that these those it its as at by from not but if then than which who whom will can may also such into over under more most other some any each their there has have had do does did you your we our they them he she his her".split(" ")
);
const TIERS = [
  { name: "Core concept", color: "#7c3aed" },
  { name: "Related concept", color: "#0ea5e9" },
  { name: "Minor term", color: "#10b981" },
];

function buildGraph(texts) {
  const freq = {};
  const perChunk = texts.map((t) => {
    const words = (t.toLowerCase().match(/[a-z][a-z0-9]{2,}/g) || []).filter((w) => !STOP.has(w));
    words.forEach((w) => (freq[w] = (freq[w] || 0) + 1));
    return new Set(words);
  });
  const top = Object.entries(freq).sort((a, b) => b[1] - a[1]).slice(0, 18).map((e) => e[0]);

  // co-occurrence edges
  const pairs = {};
  perChunk.forEach((set) => {
    const present = top.filter((w) => set.has(w));
    for (let i = 0; i < present.length; i++)
      for (let j = i + 1; j < present.length; j++) {
        const key = present[i] + "||" + present[j];
        pairs[key] = (pairs[key] || 0) + 1;
      }
  });

  // radial layout: 3 core in the middle, 6 related ring, rest outer ring
  const tierOf = (i) => (i < 3 ? 0 : i < 9 ? 1 : 2);
  const radius = [110, 260, 420];
  const tierCount = [0, 0, 0];
  top.forEach((_, i) => tierCount[tierOf(i)]++);
  const seen = [0, 0, 0];

  const nodes = top.map((w, i) => {
    const t = tierOf(i);
    const angle = (2 * Math.PI * seen[t]++) / tierCount[t];
    return {
      id: w,
      position: { x: Math.cos(angle) * radius[t], y: Math.sin(angle) * radius[t] },
      data: { label: w },
      style: {
        background: TIERS[t].color, color: "#fff", border: "none",
        borderRadius: 999, padding: "8px 16px", fontSize: 13, fontWeight: 600,
      },
    };
  });

  const edges = Object.entries(pairs)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 40)
    .map(([key, n]) => {
      const [source, target] = key.split("||");
      return {
        id: key, source, target, label: `${n}×`,
        style: { stroke: "#b7b3cc" }, labelStyle: { fontSize: 11, fill: "#6b7280" },
      };
    });

  return { nodes, edges };
}

const DEMO = buildGraph([
  "students learn algorithms data structures graphs trees sorting",
  "graphs trees algorithms complexity analysis students",
  "sorting algorithms complexity data structures",
]);

function GraphCanvas({ nodes, edges }) {
  const { fitView } = useReactFlow();

  // re-fit whenever the graph changes
  useEffect(() => {
    const t = setTimeout(() => fitView({ padding: 0.2, duration: 400 }), 50);
    return () => clearTimeout(t);
  }, [nodes, fitView]);

  return (
    <>
      <button style={btn} onClick={() => fitView({ padding: 0.2, duration: 400 })}>
        Fit view
      </button>
      <div style={{ height: 520, background: "#f4f5fb", borderRadius: 16, marginTop: 12 }}>
        <ReactFlow nodes={nodes} edges={edges} fitView nodesConnectable={false}>
          <MiniMap pannable zoomable />
          <Background />
        </ReactFlow>
      </div>
    </>
  );
}

export default function KnowledgeGraph() {
  const [docs, setDocs] = useState([]);
  const [docId, setDocId] = useState("");
  const [graph, setGraph] = useState({ nodes: [], edges: [] });
  const [msg, setMsg] = useState("");

  const loadDocs = useCallback(async () => {
    try {
      const res = await axios.get(API + PATHS.list);
      setDocs(Array.isArray(res.data) ? res.data : res.data.documents || []);
    } catch (e) {
      setMsg("Could not load documents: " + (e.response?.status || e.message));
    }
  }, []);
  useEffect(() => { loadDocs(); }, [loadDocs]);

  const generate = async (id = docId) => {
    if (!id) return setMsg("Choose a document first.");
    setMsg("Building graph...");
    try {
      const res = await axios.get(API + PATHS.chunks(id));
      const list = Array.isArray(res.data) ? res.data : res.data.chunks || [];
      const texts = list.map((c) => c.content ?? c.text ?? c.chunk_text ?? "").filter(Boolean);
      if (!texts.length) return setMsg("No chunks found. Process the document first.");
      setGraph(buildGraph(texts));
      setMsg("");
    } catch (e) {
      setMsg("Graph failed: " + (e.response?.status || e.message));
    }
  };

  const upload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    setMsg("Uploading...");
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await axios.post(API + PATHS.upload, form);
      const id = res.data.id;
      if (id) await axios.post(API + PATHS.process(id));
      await loadDocs();
      if (id) { setDocId(String(id)); await generate(id); }
      setMsg("");
    } catch (err) {
      setMsg("Upload failed: " + (err.response?.data?.detail || err.message));
    }
    e.target.value = "";
  };

  return (
    <div style={{ padding: 24 }}>
      <h2>Knowledge Graph</h2>
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
        <select value={docId} onChange={(e) => setDocId(e.target.value)} style={btn}>
          <option value="">Choose document</option>
          {docs.map((d) => (
            <option key={d.id} value={d.id}>{d.filename || d.name || `Document ${d.id}`}</option>
          ))}
        </select>
        <button style={btn} onClick={() => generate()}>Generate graph</button>
        <label style={btn}>
          Upload document
          <input type="file" hidden onChange={upload} accept=".pdf,.txt,.docx,.xlsx,.csv" />
        </label>
        <button style={btn} onClick={() => setGraph(DEMO)}>Load demo</button>
      </div>

      <div style={{ display: "flex", gap: 16, margin: "12px 0", fontSize: 13 }}>
        {TIERS.map((t) => (
          <span key={t.name}>
            <span style={{ display: "inline-block", width: 10, height: 10, borderRadius: 99, background: t.color, marginRight: 6 }} />
            {t.name}
          </span>
        ))}
      </div>
      {msg && <p style={{ color: "#b91c1c" }}>{msg}</p>}

      <ReactFlowProvider>
        <GraphCanvas nodes={graph.nodes} edges={graph.edges} />
      </ReactFlowProvider>
    </div>
  );
}

const btn = {
  padding: "8px 14px", borderRadius: 8, border: "1px solid #d4d4dc",
  background: "#fff", cursor: "pointer", fontSize: 14,
};