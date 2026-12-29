import { useSearchParams } from "react-router-dom";
export function Page({ title, sub, children }) {
  return <div className="page"><div className="pg-title"><h2>{title}</h2><p>{sub}</p></div>{children}</div>;
}
export default function TabbedPage({ title, sub, tabs }) {
  const [sp, setSp] = useSearchParams();
  const cur = tabs.find((t) => t.id === sp.get("tab")) || tabs[0];
  return (
    <Page title={title} sub={sub}>
      <div className="tabs">{tabs.map((t) => <button key={t.id} className={"tab" + (t === cur ? " on" : "")} onClick={() => setSp({ tab: t.id })}>{t.label}</button>)}</div>
      <div key={cur.id} className="tabpane">{cur.node}</div>
    </Page>
  );
}
