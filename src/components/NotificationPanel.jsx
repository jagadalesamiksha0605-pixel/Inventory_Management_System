import { useEffect, useRef, useState } from "react";
import Icon from "./Icon";
import { useStore } from "../data/store";

export default function NotificationPanel({ go, closing }) {
  const { data, setUi } = useStore();
  const scrollRef = useRef(null);
  const [moreBelow, setMoreBelow] = useState(false);
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const check = () => setMoreBelow(el.scrollTop + el.clientHeight < el.scrollHeight - 4);
    check();
    el.addEventListener("scroll", check, { passive: true });
    const ro = new ResizeObserver(check);
    ro.observe(el);
    return () => { el.removeEventListener("scroll", check); ro.disconnect(); };
  }, [data]);
  const pend = [
    ["Purchase requisitions pending", (data.prs || []).filter((r) => ["Pending Approval", "Submitted", "Pending"].includes(r.status)).length, "/procurement?tab=pr"],
    ["Inspections awaiting QC", (data.inspections || []).filter((r) => ["Pending", "On Hold"].includes(r.status)).length, "/quality?tab=pending"],
    ["Dispatches planned", (data.dispatches || []).filter((r) => r.status === "Planned").length, "/dispatch?tab=orders"],
    ["Production orders open", (data.prodOrders || []).filter((r) => ["Planned", "In Progress"].includes(r.status)).length, "/production?tab=orders"],
  ];
  const liveAlerts = data.dashboard?.alerts || [];
  return (
    <div className={"dd notif" + (closing ? " closing" : "")} style={{ left: -416, top: 36, width: 460 }}>
      <div className="dd-h"><span>Notifications</span><a onClick={() => setUi("read", true)}>Mark all as read</a></div>
      <div className="notif-scroll" ref={scrollRef}>
      <h4>Pending activities</h4>
      {pend.map(([l, n, to]) => <div key={l} className="dd-item" onClick={() => go(to)}><span style={{ flex: 1 }}>{l}</span><b style={{ minWidth: 0 }}>{n}</b></div>)}
      <h4>Inventory alerts</h4>
      {liveAlerts.length === 0 && <div className="dd-empty">No open alerts</div>}
      {liveAlerts.map(([ic, col, text, time, to, code]) => (
        <div key={code || text} className="dd-item" onClick={() => go(to || "/ai")}>
          <Icon name={ic} size={15} color={col} /><span style={{ flex: 1 }}>{text}</span><small>{time}</small>
        </div>
      ))}
      </div>
      {moreBelow && <div className="notif-fade" aria-hidden />}
    </div>
  );
}
