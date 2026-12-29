import { useState } from "react";
import Icon from "./Icon";
import { usePopup } from "./Popup";
import { useStore } from "../data/store";
import { apiPost } from "../data/api";

export default function Alerts({ onViewAll }) {
  const { data, refresh } = useStore();
  const { show, node } = usePopup();
  const [seen, setSeen] = useState({});
  const alerts = data.dashboard?.alerts || [];

  const acknowledge = async (code, key) => {
    setSeen((s) => ({ ...s, [key]: true }));
    if (code) {
      try {
        await apiPost(`/api/ai/alerts/${encodeURIComponent(code)}/status?status=Acknowledged`, {});
        await refresh();
      } catch {
        /* fallback silently if offline */
      }
    }
  };

  return (
    <section className="panel alerts zoom-panel">
      <h3><Icon name="Bell" size={17} color="#f59a1f" />Alerts &amp; Notifications<a role="button" tabIndex={0} onClick={onViewAll}>View All</a></h3>
      <ul>
        {alerts.length === 0 && (
          <li style={{ cursor: "default" }}><p style={{ color: "#9fb2d3" }}>No open alerts</p></li>
        )}
        {alerts.map(([ic, c, t, time, , code]) => (
          <li
            key={code || t}
            className={seen[t] ? "seen" : ""}
            role="button"
            tabIndex={0}
            onClick={(e) => show(e.currentTarget, {
              title: "Alert",
              icon: ic,
              color: c,
              side: "right",
              note: t,
              lines: [["Raised", time], ["Status", seen[t] ? "Acknowledged" : "Open"]],
              action: seen[t] ? null : { label: "Mark as acknowledged", run: () => acknowledge(code, t) },
            })}
          >
            <Icon name={ic} size={19} color={c} /><p>{t}</p><span>{time}</span>
          </li>
        ))}
      </ul>
      {node}
    </section>
  );
}
