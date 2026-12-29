import { useRef } from "react";

/* Subtle 3D tilt + cursor spotlight for cards. Only on fine pointers, never under reduced motion.
   Sets CSS vars --rx/--ry (rotation) and --mx/--my (spotlight position); CSS does the rest. */
export function useTilt(maxDeg = 6.5) {
  const ref = useRef(null);
  let raf = 0;

  const enabled = () =>
    typeof window !== "undefined" &&
    window.matchMedia?.("(pointer:fine)").matches &&
    !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  const move = (e) => {
    const el = ref.current;
    if (!el || !enabled()) return;
    const r = el.getBoundingClientRect();
    const px = (e.clientX - r.left) / r.width;
    const py = (e.clientY - r.top) / r.height;
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(() => {
      el.style.setProperty("--ry", `${(px - 0.5) * maxDeg * 2}deg`);
      el.style.setProperty("--rx", `${(0.5 - py) * maxDeg * 2}deg`);
      el.style.setProperty("--mx", `${px * 100}%`);
      el.style.setProperty("--my", `${py * 100}%`);
    });
  };

  const leave = () => {
    const el = ref.current;
    if (!el) return;
    el.style.setProperty("--rx", "0deg");
    el.style.setProperty("--ry", "0deg");
  };

  return { ref, bind: { onPointerMove: move, onPointerLeave: leave } };
}
