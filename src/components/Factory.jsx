// Industrial skyline drawn with SVG (no raster image is used)
export default function Factory({ className, variant = "top" }) {
  const lights = [];
  for (let i = 0; i < 46; i++) {
    const x = 60 + ((i * 37) % 430), y = 150 + ((i * 53) % 100);
    lights.push(<rect key={i} x={x} y={y} width="3" height="3" fill={i % 3 ? "#f5a339" : "#ffd27a"} opacity=".85" />);
  }
  return (
    <svg className={className} viewBox="0 0 560 300" preserveAspectRatio="xMidYMax slice" aria-hidden>
      <defs>
        <linearGradient id={`g-${variant}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1d3a63" /><stop offset="1" stopColor="#0b1a33" />
        </linearGradient>
        <radialGradient id={`h-${variant}`} cx=".55" cy=".85" r=".6">
          <stop offset="0" stopColor="#f59a1f" stopOpacity=".55" /><stop offset="1" stopColor="#f59a1f" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect width="560" height="300" fill={`url(#h-${variant})`} />
      <g fill={`url(#g-${variant})`} stroke="#2b4f82" strokeWidth="1">
        <rect x="20" y="170" width="120" height="130" /><rect x="40" y="120" width="14" height="50" />
        <rect x="150" y="140" width="90" height="160" /><rect x="170" y="60" width="16" height="80" />
        <rect x="200" y="90" width="12" height="50" /><rect x="250" y="175" width="160" height="125" />
        <polygon points="250,175 290,150 330,175" /><polygon points="330,175 370,150 410,175" />
        <rect x="420" y="130" width="70" height="170" /><rect x="440" y="40" width="18" height="90" />
        <rect x="498" y="190" width="62" height="110" />
      </g>
      <g stroke="#3a6199" strokeWidth="1.2" fill="none"><path d="M0 255H560M90 255V200M330 255V210M380 255V195" /></g>
      {lights}
    </svg>
  );
}
