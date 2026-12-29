import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search } from "lucide-react";
import { useStore } from "../data/store";
import { SEARCH } from "../data/inventoryData";

export default function SearchBar({ open, setOpen }) {
  const nav = useNavigate();
  const { data } = useStore();
  const [q, setQ] = useState("");
  const term = q.trim().toLowerCase();
  const results = term ? SEARCH.flatMap((s) => (data[s.coll] || []).filter((r) => s.text(r).toLowerCase().includes(term)).map((r) => ({ s, r }))).slice(0, 8) : [];
  const go = ({ s, r }) => { setOpen(null); setQ(""); nav(`${s.to}&open=${encodeURIComponent(r[s.id])}`); };
  return (
    <div className="search" data-pop>
      <Search size={15} />
      <input placeholder="Search material, PO, GRN, batch..." value={q} onFocus={() => setOpen("search")}
        onChange={(e) => { setQ(e.target.value); setOpen("search"); }}
        onKeyDown={(e) => { if (e.key === "Enter" && results[0]) go(results[0]); if (e.key === "Escape") setOpen(null); }} />
      {open && term && (
        <div className="dd" style={{ left: 0, top: 36, width: 380 }}>
          {results.length === 0 && <div className="dd-empty">No matching records</div>}
          {results.map((x) => <div key={x.s.label + x.r[x.s.id]} className="dd-item" onClick={() => go(x)}><b>{x.s.label}</b><span>{x.s.text(x.r)}</span></div>)}
        </div>
      )}
    </div>
  );
}
