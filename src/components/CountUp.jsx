import { useEffect, useRef, useState } from "react";

/* Tweens numeric display values (plain numbers or formatted strings like "₹ 5.38 Cr",
   "1,234", "42") from 0 to target, preserving prefix/suffix/decimals.
   Non-numeric values render as-is. Animates only when `value` actually changes. */
export default function CountUp({ value, ms = 800, className }) {
  const str = String(value ?? "");
  const m = str.match(/^([^\d-]*)(-?[\d,]*\.?\d+)(.*)$/);
  const numeric = !!m && m[2] !== "" && !isNaN(parseFloat(m[2].replace(/,/g, "")));
  const target = numeric ? parseFloat(m[2].replace(/,/g, "")) : 0;
  const decimals = numeric ? (m[2].split(".")[1] || "").length : 0;
  const grouped = numeric && m[2].includes(",");
  const [n, setN] = useState(numeric ? 0 : value);
  const [chg, setChg] = useState(false);
  const raf = useRef(0);
  const prev = useRef(str);

  useEffect(() => {
    if (!numeric) { setN(value); return; }
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduce) { setN(value); return; }
    if (prev.current !== str) {
      prev.current = str;
      setChg(true);
      setTimeout(() => setChg(false), 1100);
    }
    const t0 = performance.now();
    const tick = (t) => {
      const p = Math.min(1, (t - t0) / ms);
      const e = 1 - Math.pow(1 - p, 3);
      setN(target * e);
      if (p < 1) raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [str, ms]); // eslint-disable-line

  if (!numeric) return <span className={className}>{value}</span>;
  const num = decimals
    ? n.toFixed(decimals)
    : grouped
      ? Math.round(n).toLocaleString("en-IN")
      : String(Math.round(n));
  return <span className={(className ? className + " " : "") + (chg ? "chg" : "")}>{m[1]}{num}{m[3]}</span>;
}
