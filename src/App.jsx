import { useEffect, useState } from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation, useNavigate } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import Header from "./components/Header";
import { StoreProvider, useStore } from "./data/store";
import { setToken } from "./data/api";
import StartupScreen from "./components/StartupScreen";
import AccessDeniedModal from "./components/AccessDeniedModal";
import Dashboard from "./pages/Dashboard";
import MaterialMaster from "./pages/MaterialMaster";
import Procurement from "./pages/Procurement";
import InwardGRN from "./pages/InwardGRN";
import QualityControl from "./pages/QualityControl";
import Warehouse from "./pages/Warehouse";
import MaterialIssue from "./pages/MaterialIssue";
import Production from "./pages/Production";
import FinishedGoods from "./pages/FinishedGoods";
import Dispatch from "./pages/Dispatch";
import StockAudit from "./pages/StockAudit";
import Reports from "./pages/Reports";
import Payments from "./pages/Payments";
import AIIntelligence from "./pages/AIIntelligence";
import Administration from "./pages/Administration";

const W = 1280, H = 720;
// Design canvas is 1280x720; it scales uniformly to fit any viewport.
function useFitScale() {
  const calc = () => Math.min(window.innerWidth / W, window.innerHeight / H);
  const [s, setS] = useState(calc);
  useEffect(() => {
    const f = () => setS(calc());
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  return s;
}

// Below this width the dashboard switches from the scaled desktop canvas to a fluid responsive layout.
const FLUID_BELOW = 1100;
function useFluid() {
  const calc = () => window.innerWidth < FLUID_BELOW;
  const [f, setF] = useState(calc);
  useEffect(() => {
    const h = () => setF(calc());
    window.addEventListener("resize", h);
    return () => window.removeEventListener("resize", h);
  }, []);
  return f;
}

// Canvas widens (never below 1280) so the dashboard fills the full window width with no side gaps.
function useViewport() {
  const [v, setV] = useState({ w: window.innerWidth, h: window.innerHeight });
  useEffect(() => { const f = () => setV({ w: window.innerWidth, h: window.innerHeight }); window.addEventListener("resize", f); return () => window.removeEventListener("resize", f); }, []);
  return v;
}

// Route-level permission gate: hides unauthorized modules behind the same
// access-denied UX used for API 403s, and blocks direct URL access.
function PermGate({ perm, anyOf, module, children }) {
  const { can } = useStore();
  const nav = useNavigate();
  const ok = anyOf ? anyOf.some((p) => can(p)) : can(perm);
  if (ok) return children;
  return (
    <AccessDeniedModal
      isOpen={true}
      onClose={() => nav("/")}
      accessDenied={{
        message: `You don't have permission to view ${module || "this module"}.`,
        required_permission: perm || anyOf?.join(" or "),
        module: module || "Module",
        action: "view",
        reason: "missing_permission",
      }}
    />
  );
}

function Shell() {
  const scale = useFitScale();
  const fluid = useFluid();
  const { w: vw, h: vh } = useViewport();
  const [navOpen, setNavOpen] = useState(false);
  const loc = useLocation();
  useEffect(() => { setNavOpen(false); }, [loc.pathname, fluid]);

  // Magnetic pull on primary buttons (fine pointers only, ≤2px, rAF-throttled)
  useEffect(() => {
    if (!window.matchMedia?.("(pointer:fine)").matches || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0, active = null;
    const reset = (b) => { if (b) { b.style.transition = "transform .18s ease-out"; b.style.transform = ""; } };
    const move = (e) => {
      const b = e.target.closest?.(".btn.primary");
      if (active && active !== b) reset(active);
      active = b || null;
      if (!b) return;
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const r = b.getBoundingClientRect();
        const dx = Math.max(-4, Math.min(4, (e.clientX - (r.left + r.width / 2)) * 0.22));
        const dy = Math.max(-4, Math.min(4, (e.clientY - (r.top + r.height / 2)) * 0.22));
        b.style.transition = "transform .1s ease-out";
        b.style.transform = `translate(${dx.toFixed(1)}px, ${dy.toFixed(1)}px)`;
      });
    };
    const leave = (e) => { if (active && !active.contains(e.relatedTarget)) reset(active); active = null; };
    document.addEventListener("pointermove", move, { passive: true });
    document.addEventListener("pointerout", leave, { passive: true });
    return () => { document.removeEventListener("pointermove", move); document.removeEventListener("pointerout", leave); cancelAnimationFrame(raf); };
  }, []);

  // Global golden sparkle on real clicks (delegated, DOM-only, no React re-renders)
  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const onClick = (e) => {
      if (e.detail === 0) return; // keyboard-activated clicks
      if (e.target.closest?.("input, textarea, select, [contenteditable='true'], [contenteditable='']")) return;
      const box = document.createElement("div");
      box.className = "sparkle-burst";
      box.style.left = e.clientX + "px";
      box.style.top = e.clientY + "px";
      const n = 18 + Math.floor(Math.random() * 8); // 18–25 particles
      for (let i = 0; i < n; i++) {
        const p = document.createElement("i");
        const kind = Math.random();
        if (kind < 0.62) { /* glowing dot */ }
        else if (kind < 0.9) p.className = "spark";
        else p.className = "spark big";
        const ang = Math.random() * Math.PI * 2;
        const dist = 30 + Math.random() * 62; // 30–92px spread
        p.style.setProperty("--dx", (Math.cos(ang) * dist).toFixed(1) + "px");
        p.style.setProperty("--dy", (Math.sin(ang) * dist).toFixed(1) + "px");
        p.style.setProperty("--sz", (p.className.includes("big") ? 5.5 + Math.random() * 3 : 2.6 + Math.random() * 2.8).toFixed(1) + "px");
        p.style.setProperty("--rot", Math.floor(Math.random() * 360) + "deg");
        p.style.setProperty("--d", (Math.random() * 0.15).toFixed(2) + "s");
        box.appendChild(p);
      }
      document.body.appendChild(box);
      setTimeout(() => box.remove(), 950);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);

  // Global status tooltip — delegated hover on any [data-tip] element.
  // Rendered on document.body with position:fixed so it is never clipped by cards/tables/modals/scroll containers.
  useEffect(() => {
    let tip = null, anchor = null, raf = 0;
    const hide = () => { if (tip) { tip.classList.remove("show"); setTimeout(() => tip?.remove(), 160); tip = null; } anchor = null; };
    const show = (el) => {
      const text = el.getAttribute("data-tip");
      if (!text) return;
      hide();
      anchor = el;
      tip = document.createElement("div");
      tip.className = "gtip";
      tip.textContent = text;
      document.body.appendChild(tip);
      const r = el.getBoundingClientRect();
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      let x = r.left + r.width / 2 - tw / 2;
      x = Math.max(8, Math.min(window.innerWidth - tw - 8, x));
      let y = r.top - th - 8;
      if (y < 8) y = r.bottom + 8; // flip below when no room above
      tip.style.left = x + "px";
      tip.style.top = y + "px";
      raf = requestAnimationFrame(() => tip?.classList.add("show"));
    };
    const over = (e) => {
      const el = e.target.closest?.("[data-tip]");
      if (el === anchor) return;
      if (el) show(el); else hide();
    };
    const scrollHide = () => hide();
    document.addEventListener("mouseover", over, true);
    document.addEventListener("scroll", scrollHide, true);
    window.addEventListener("resize", scrollHide);
    return () => {
      document.removeEventListener("mouseover", over, true);
      document.removeEventListener("scroll", scrollHide, true);
      window.removeEventListener("resize", scrollHide);
      cancelAnimationFrame(raf); hide();
    };
  }, []);
  const { toast } = useStore();
  const [accessDenied, setAccessDenied] = useState(null);

  // Listen for access denied events from API layer
  useEffect(() => {
    const handleAccessDenied = (event) => {
      setAccessDenied(event.detail);
    };
    window.addEventListener("access-denied", handleAccessDenied);
    return () => window.removeEventListener("access-denied", handleAccessDenied);
  }, []);

  const closeAccessDenied = () => {
    setAccessDenied(null);
  };

  return (
    <div className={"viewport" + (fluid ? " fluid" : "") + (navOpen ? " nav-open" : "")}>
      <div className="canvas" style={fluid ? undefined : { width: Math.max(W, vw / scale), height: Math.max(H, vh / scale), transform: `scale(${scale})` }}>
        <>
          <Sidebar />
          {fluid && navOpen && <div className="nav-scrim" onClick={() => setNavOpen(false)} />}
          <Header onMenu={fluid ? () => setNavOpen((v) => !v) : null} />
          <main className="main">
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/materials" element={<PermGate perm="material.read" module="Material Master"><MaterialMaster /></PermGate>} />
              <Route path="/procurement" element={<PermGate perm="procurement.read" module="Procurement"><Procurement /></PermGate>} />
              <Route path="/inward" element={<PermGate perm="inward.read" module="Inward & GRN"><InwardGRN /></PermGate>} />
              <Route path="/quality" element={<PermGate perm="qc.read" module="Quality Control"><QualityControl /></PermGate>} />
              <Route path="/warehouse" element={<PermGate perm="warehouse.read" module="Warehouse"><Warehouse /></PermGate>} />
              <Route path="/issue" element={<PermGate perm="issue.read" module="Material Issue"><MaterialIssue /></PermGate>} />
              <Route path="/production" element={<PermGate perm="production.read" module="Production"><Production /></PermGate>} />
              <Route path="/finished-goods" element={<PermGate perm="finished.read" module="Finished Goods"><FinishedGoods /></PermGate>} />
              <Route path="/dispatch" element={<PermGate perm="dispatch.read" module="Dispatch"><Dispatch /></PermGate>} />
              <Route path="/audit" element={<PermGate perm="audit.read" module="Stock Audit"><StockAudit /></PermGate>} />
              <Route path="/reports" element={<PermGate perm="reports.read" module="Reports & Analytics"><Reports /></PermGate>} />
              <Route path="/payments" element={<PermGate anyOf={["payment.read", "budget.read"]} perm="payment.read" module="Payment & Budget"><Payments /></PermGate>} />
              <Route path="/ai" element={<PermGate perm="ai.read" module="AI Intelligence"><AIIntelligence /></PermGate>} />
              <Route path="/admin" element={<PermGate perm="admin.read" module="Administration"><Administration /></PermGate>} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
        </>
        {toast && <div className={`toast ${toast.type}`}>{toast.msg}</div>}
        {accessDenied && (
          <AccessDeniedModal
            isOpen={true}
            onClose={closeAccessDenied}
            accessDenied={accessDenied}
          />
        )}
      </div>
    </div>
  );
}

function AppRoot() {
  const { bootstrapped, bootProgress, bootMessage, bootError, ui, retryBootstrap, sessionReady, sessionError } = useStore();
  const [showStartup, setShowStartup] = useState(true);

  // Expired/invalid token -> clear it and bootstrap a fresh local demo session
  useEffect(() => {
    const onExpired = () => { setToken(null); window.location.reload(); };
    window.addEventListener("session-expired", onExpired);
    return () => window.removeEventListener("session-expired", onExpired);
  }, []);

  useEffect(() => {
    if (!bootstrapped || !sessionReady || !ui.user) return;
    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const id = setTimeout(() => setShowStartup(false), reduceMotion ? 0 : 500);
    return () => clearTimeout(id);
  }, [bootstrapped, sessionReady, ui.user]);

  const isAuthenticated = Boolean(ui.user);

  return (
    <>
      {bootstrapped && sessionReady && isAuthenticated && <Shell />}
      {sessionReady && !isAuthenticated && (
        <StartupScreen
          progress={100}
          message="Preparing the local portfolio demonstration..."
          error={sessionError || "Local Plant Manager demo access is unavailable."}
          plant={ui.plant}
          onRetry={() => window.location.reload()}
        />
      )}
      {showStartup && (isAuthenticated || !sessionReady) && (
        <StartupScreen
          progress={bootProgress}
          message={bootMessage}
          error={bootError}
          plant={ui.plant}
          fading={bootstrapped}
          onRetry={retryBootstrap}
          onTransitionEnd={() => setShowStartup(false)}
        />
      )}
    </>
  );
}

export default function App() {
  return <BrowserRouter><StoreProvider><AppRoot /></StoreProvider></BrowserRouter>;
}
