import Icon from "./Icon";
import { usePopup } from "./Popup";
import { useStore } from "../data/store";

export default function AIInsights() {
  const { data } = useStore();
  const { show, node } = usePopup();
  const insights = data.dashboard?.insights || [];

  return (
    <section className="panel ai zoom-panel">
      <h3><Icon name="Sparkle" size={18} color="#f59a1f" />AI Insights<span className="badge">AI</span></h3>
      <ul>
        {insights.length === 0 && (
          <li style={{ cursor: "default" }}><p style={{ color: "#9fb2d3" }}>No active AI insights right now.</p></li>
        )}
        {insights.map(([ic, text, c, , rec]) => (
          <li
            key={text}
            role="button"
            tabIndex={0}
            onClick={(e) => show(e.currentTarget, { title: "AI Insight", icon: ic, color: c, side: "right", note: text, lines: [["Suggested action", rec || "Review AI Intelligence module"]] })}
          >
            <div className="ai-ic" style={{ color: c, borderColor: c + "55" }}><Icon name={ic} size={16} /></div>
            <p>{text}</p>
          </li>
        ))}
      </ul>
      {node}
    </section>
  );
}
