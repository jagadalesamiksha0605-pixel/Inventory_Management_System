import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Icon from "./Icon";

/*
  Small, clean info popup used by the dashboard (sidebar items, KPI/stat cards, icons, rows).
  Usage:
    const { show, node } = usePopup();
    <div onClick={(e) => show(e.currentTarget, { title, color, icon, lines: [["Label", "Value"]], note, action })}/>
    ...render {node} anywhere in the component.
  It is portalled into the scaled .canvas so it follows the 1280x720 design scale and never gets clipped.
*/
export function usePopup() {
  const [pop, setPop] = useState(null);
  const close = useCallback(() => setPop(null), []);
  const show = useCallback((el, cfg) => {
    setPop((cur) => (cur && cur.el === el ? null : { el, cfg }));
  }, []);
  const node = pop ? <PopupBox key={pop.cfg.title} el={pop.el} cfg={pop.cfg} onClose={close} /> : null;
  return { show, close, node, open: !!pop };
}

function PopupBox({ el, cfg, onClose }) {
  const ref = useRef(null);
  const [pos, setPos] = useState({ left: -9999, top: -9999 });
  const host = el.closest(".canvas") || document.querySelector(".canvas");

  useLayoutEffect(() => {
    if (!host || !ref.current) return;
    const cr = host.getBoundingClientRect();
    const k = cr.width / host.offsetWidth || 1; // current scale of the design canvas
    const a = el.getBoundingClientRect();
    const w = ref.current.offsetWidth, h = ref.current.offsetHeight;
    const cw = host.offsetWidth, ch = host.offsetHeight;
    const ax = (a.left - cr.left) / k, ay = (a.top - cr.top) / k, aw = a.width / k, ah = a.height / k;
    let left, top;
    if (cfg.side === "right") { left = ax + aw + 10; top = ay + ah / 2 - h / 2; }
    else { left = ax + aw / 2 - w / 2; top = ay + ah + 8; if (top + h > ch - 8) top = ay - h - 8; }
    left = Math.max(8, Math.min(left, cw - w - 8));
    top = Math.max(8, Math.min(top, ch - h - 8));
    setPos({ left, top });
  }, [el, host, cfg]);

  useEffect(() => {
    const down = (e) => { if (!ref.current?.contains(e.target) && !el.contains(e.target)) onClose(); };
    const key = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("mousedown", down);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", down); document.removeEventListener("keydown", key); };
  }, [el, onClose]);

  if (!host) return null;
  const c = cfg.color || "#f59a1f";
  return createPortal(
    <div ref={ref} className="pop" onClick={(e) => e.stopPropagation()} style={{ left: pos.left, top: pos.top, "--pc": c }} role="dialog" aria-label={cfg.title}>
      <div className="pop-h">
        {cfg.icon && <span className="pop-ic"><Icon name={cfg.icon} size={15} color={c} /></span>}
        <b>{cfg.title}</b>
        <button className="pop-x" aria-label="Close" onClick={onClose}><Icon name="X" size={13} /></button>
      </div>
      {cfg.lines && (
        <dl className="pop-l">
          {cfg.lines.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        </dl>
      )}
      {cfg.note && <p className="pop-n">{cfg.note}</p>}
      {cfg.action && (
        <button className="pop-a" onClick={() => { cfg.action.run?.(); onClose(); }}>{cfg.action.label}</button>
      )}
    </div>,
    host
  );
}
