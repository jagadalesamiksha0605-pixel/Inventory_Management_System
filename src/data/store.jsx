import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { apiGet, apiPost, getToken, setToken } from "./api";
import { DEFAULT_SETTINGS } from "./inventoryData";

const P = "rios:v1:";
const load = (k, def) => {
  try {
    const v = localStorage.getItem(P + k);
    return v ? JSON.parse(v) : def;
  } catch {
    return def;
  }
};
const save = (k, v) => {
  try {
    localStorage.setItem(P + k, JSON.stringify(v));
  } catch {
    /* storage unavailable */
  }
};

const EMPTY_DATA = {
  plants: [],
  categories: [],
  materials: [],
  suppliers: [],
  quotations: [],
  prs: [],
  pos: [],
  gateEntries: [],
  grns: [],
  inspections: [],
  warehouses: [],
  locations: [],
  whstock: [],
  ledger: [],
  transfers: [],
  issueRequests: [],
  issues: [],
  returns: [],
  finished: [],
  prodOrders: [],
  machines: [],
  maintenanceOrders: [],
  customers: [],
  invoices: [],
  dispatches: [],
  financeSummary: null,
  budgets: [],
  budgetReservations: [],
  supplierInvoices: [],
  supplierPayments: [],
  audits: [],
  auditLines: [],
  users: [],
  roles: [],
  dashboard: null,
  aiOverview: { alerts: [], demand: [], lowstock: [], excess: [] },
  reportsSummary: { wastage: [], ageing: [], branchComparison: [] },
};

const Ctx = createContext(null);
export const useStore = () => useContext(Ctx);

const BOOT_WAIT_STAGES = [
  { delay: 160, pct: 24, msg: "Connecting to the database..." },
  { delay: 460, pct: 42, msg: "Loading inventory data..." },
  { delay: 860, pct: 58, msg: "Preparing procurement and warehouse modules..." },
  { delay: 1320, pct: 72, msg: "Initializing production and dispatch modules..." },
  { delay: 1850, pct: 84, msg: "Preparing analytics and demand intelligence..." },
];

export function StoreProvider({ children }) {
  const [data, setData] = useState(EMPTY_DATA);
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState(null);
  const [bootstrapped, setBootstrapped] = useState(false);
  const [bootProgress, setBootProgress] = useState(10);
  const [bootMessage, setBootMessage] = useState("Initializing Inventory Management System...");
  const [bootError, setBootError] = useState(null);
  const [ui, setUiState] = useState(() => ({
    plant: load("plant", "PLT-01"),
    range: load("range", { from: "2025-01-01", to: "2025-01-31" }),
    settings: load("settings", DEFAULT_SETTINGS),
    read: load("read", false),
    user: null, // Loaded from the active Plant Manager demo session
  }));
  const [toast, setToast] = useState(null);
  const [sessionReady, setSessionReady] = useState(false);
  const [sessionError, setSessionError] = useState(null);
  const timer = useRef();
  const bootstrappedRef = useRef(false);
  const bootProgressRef = useRef(10);
  const bootTimersRef = useRef([]);
  const bootSeqRef = useRef(0);
  const mountedRef = useRef(true);

  const setBootStep = useCallback((pct, msg) => {
    bootProgressRef.current = pct;
    setBootProgress(pct);
    if (msg) setBootMessage(msg);
  }, []);

  const clearBootTimers = useCallback(() => {
    bootTimersRef.current.forEach((id) => clearTimeout(id));
    bootTimersRef.current = [];
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      clearBootTimers();
    };
  }, [clearBootTimers]);

  const notify = useCallback((msg, type = "success") => {
    setToast({ msg, type });
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setToast(null), 3000);
  }, []);

  // Restore a valid session, or request the backend's explicitly enabled
  // loopback-only Plant Manager portfolio session without a login form.
  useEffect(() => {
    let alive = true;
    const startSession = async () => {
      setSessionError(null);
      const storedToken = getToken();
      if (storedToken) {
        try {
          const user = await apiGet("/api/auth/me");
          if (alive) setUiState((s) => ({ ...s, user }));
          if (alive) setSessionReady(true);
          return;
        } catch {
          setToken(null);
        }
      }
      try {
        const session = await apiPost("/api/auth/demo-session", {});
        setToken(session.access_token);
        if (alive) setUiState((s) => ({ ...s, user: session.user }));
      } catch (err) {
        if (alive) setSessionError(err.message || "Local Plant Manager demo access is unavailable.");
      } finally {
        if (alive) setSessionReady(true);
      }
    };
    startSession();
    return () => {
      alive = false;
    };
  }, []);

  const refresh = useCallback(async (branchCode) => {
    // Wait for session bootstrap before requesting protected dashboard data.
    if (!getToken()) {
      return;
    }
    const branch = branchCode ?? ui.plant;
    const isInitialBoot = !bootstrappedRef.current;
    const seq = ++bootSeqRef.current;

    if (isInitialBoot) {
      clearBootTimers();
      setBootError(null);
      setBootStep(10, "Initializing Inventory Management System...");

      BOOT_WAIT_STAGES.forEach((stage) => {
        const id = setTimeout(() => {
          if (!mountedRef.current || bootstrappedRef.current || bootSeqRef.current !== seq) return;
          if (stage.pct > bootProgressRef.current) {
            setBootStep(stage.pct, stage.msg);
          }
        }, stage.delay);
        bootTimersRef.current.push(id);
      });
    }

    try {
      setLoading(true);
      const qs = branch ? `?branch=${encodeURIComponent(branch)}` : "";
      const snap = await apiGet(`/api/bootstrap${qs}`);
      if (!mountedRef.current || (isInitialBoot && bootSeqRef.current !== seq)) return;

      setData({ ...EMPTY_DATA, ...snap });
      if (snap.settings) {
        setUiState((u) => ({ ...u, settings: snap.settings }));
      }
      setApiError(null);

      if (isInitialBoot && !bootstrappedRef.current) {
        clearBootTimers();
        const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
        if (reduceMotion) {
          setBootStep(100, "Almost ready...");
          bootstrappedRef.current = true;
          setBootstrapped(true);
          return;
        }

        // Verify hydrated data slices and step cleanly through remaining stages without faking 100% early
        const postStages = [];
        if (snap.materials || snap.whstock) {
          postStages.push({ pct: 44, msg: "Loading inventory data..." });
        }
        if (snap.pos || snap.warehouses || snap.grns) {
          postStages.push({ pct: 64, msg: "Preparing procurement and warehouse modules..." });
        }
        if (snap.prodOrders || snap.dispatches) {
          postStages.push({ pct: 80, msg: "Initializing production and dispatch modules..." });
        }
        if (snap.dashboard || snap.aiOverview) {
          postStages.push({ pct: 90, msg: "Preparing analytics and demand intelligence..." });
        }
        postStages.push({ pct: 96, msg: "Almost ready..." });

        const currentPct = bootProgressRef.current;
        const remaining = postStages.filter((s) => s.pct > currentPct);
        let elapsed = 0;
        remaining.forEach((s, idx) => {
          elapsed += idx === 0 ? 80 : 140;
          const id = setTimeout(() => {
            if (!mountedRef.current || bootstrappedRef.current || bootSeqRef.current !== seq) return;
            setBootStep(s.pct, s.msg);
          }, elapsed);
          bootTimersRef.current.push(id);
        });

        const readyAt = elapsed + 160;
        const id100 = setTimeout(() => {
          if (!mountedRef.current || bootstrappedRef.current || bootSeqRef.current !== seq) return;
          setBootStep(100, "Almost ready...");
        }, readyAt);
        bootTimersRef.current.push(id100);

        const doneId = setTimeout(() => {
          if (!mountedRef.current || bootstrappedRef.current || bootSeqRef.current !== seq) return;
          bootstrappedRef.current = true;
          setBootstrapped(true);
        }, readyAt + 240);
        bootTimersRef.current.push(doneId);
      }
    } catch (err) {
      if (!mountedRef.current || (isInitialBoot && bootSeqRef.current !== seq)) return;
      const msg = err.message || "Unable to connect to Inventory Management System backend API";
      setApiError(msg);
      if (isInitialBoot && !bootstrappedRef.current) {
        clearBootTimers();
        setBootError(msg);
      }
    } finally {
      if (mountedRef.current) {
        setLoading(false);
      }
    }
  }, [ui.plant, clearBootTimers, setBootStep]);

  useEffect(() => {
    refresh(ui.plant);
  }, [ui.plant, refresh]);

  useEffect(() => {
    if (sessionReady && getToken()) refresh(ui.plant);
  }, [sessionReady, refresh, ui.plant]);

  const retryBootstrap = useCallback(() => {
    if (bootstrappedRef.current) return;
    refresh(ui.plant);
  }, [refresh, ui.plant]);

  const setColl = useCallback((k, fn) => {
    setData((d) => ({ ...d, [k]: typeof fn === "function" ? fn(d[k]) : fn }));
  }, []);

  const setUi = useCallback((k, v) => {
    // Persist view preferences only - user/role state is refreshed from /api/auth/me each session.
    if (k !== "user") save(k, v);
    setUiState((u) => ({ ...u, [k]: v }));
  }, []);

  const can = useCallback(
    (perm) => {
      const perms = ui.user?.permissions || [];
      return perms.includes("*") || perms.includes(perm);
    },
    [ui.user]
  );

  const runApi = useCallback(
    async (fn, successMsg) => {
      try {
        const res = await fn();
        await refresh();
        if (successMsg) notify(typeof successMsg === "function" ? successMsg(res) : successMsg, "success");
        return res;
      } catch (err) {
        notify(err.message || "Operation failed", "error");
        throw err;
      }
    },
    [refresh, notify]
  );

  const resetAll = useCallback(async () => {
    await runApi(() => apiPost("/api/ai/analyze", {}), "Analysis refreshed from database");
  }, [runApi]);

  return (
    <Ctx.Provider
      value={{
        data,
        setData,
        setColl,
        ui,
        setUi,
        notify,
        toast,
        resetAll,
        loading,
        apiError,
        refresh,
        runApi,
        bootstrapped,
        bootProgress,
        bootMessage,
        bootError,
        retryBootstrap,
        sessionReady,
        sessionError,
        can,
      }}
    >
      {children}
    </Ctx.Provider>
  );
}
