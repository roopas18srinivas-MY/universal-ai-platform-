import KnowledgeGraph from "./pages/KnowledgeGraph";

export default function App() {
  return <KnowledgeGraph />;
}
import { Routes, Route, Link } from "react-router-dom";
import KnowledgeGraph from "./pages/KnowledgeGraph";

export default function App() {
  return (
    <>
      <nav style={{ padding: 12, display: "flex", gap: 16 }}>
        <Link to="/">Home</Link>
        <Link to="/knowledge-graph">Knowledge Graph</Link>
      </nav>
      <Routes>
        <Route path="/" element={<h2 style={{ padding: 24 }}>Home</h2>} />
        <Route path="/knowledge-graph" element={<KnowledgeGraph />} />
      </Routes>
    </>
  );
}