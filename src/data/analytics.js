// Rule-based helpers shared by Reports and AI Intelligence (no external AI API).
export const issueRates = (issues) => {
  const m = {};
  issues.forEach((i) => {
    const x = m[i.material] || (m[i.material] = { total: 0, n: 0, min: i.date, max: i.date, last: 0, lastDate: "" });
    x.total += Number(i.qty); x.n++;
    if (i.date < x.min) x.min = i.date;
    if (i.date > x.max) x.max = i.date;
    if (i.date >= x.lastDate) { x.lastDate = i.date; x.last = Number(i.qty); }
  });
  Object.values(m).forEach((x) => {
    x.span = Math.max(7, (new Date(x.max) - new Date(x.min)) / 864e5 + 1);
    x.daily = x.total / x.span;
  });
  return m;
};
export const stockStatus = (m) => {
  const s = Number(m.stock), mn = Number(m.min), mx = Number(m.max);
  if (s < mn) return "Low";
  if (mx > 0 && s > mx + 1e-6) return "Excess";
  if (mx > 0 && s >= mx - 1e-6) return "At Maximum";
  return "In Stock";
};
export const today = () => new Date().toISOString().slice(0, 10);
