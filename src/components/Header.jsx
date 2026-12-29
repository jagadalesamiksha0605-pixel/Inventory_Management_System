import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import Icon from "./Icon";
import Factory from "./Factory";
import SearchBar from "./SearchBar";
import NotificationPanel from "./NotificationPanel";
import Modal from "./Modal";
import { useStore } from "../data/store";

export default function Header({ onMenu }) {
  const nav = useNavigate();
  const { data, ui, setUi, notify } = useStore();
  const [open, setOpen] = useState(null);
  const [profile, setProfile] = useState(false);
  const [bellClosing, setBellClosing] = useState(false);
  const closeTimer = useRef();
  const openRef = useRef(open);
  openRef.current = open;
  const closeBell = () => {
    setBellClosing(true);
    clearTimeout(closeTimer.current);
    closeTimer.current = setTimeout(() => { setOpen(null); setBellClosing(false); }, 260);
  };
  useEffect(() => {
    const h = (e) => {
      if (e.target.closest("[data-pop]")) return;
      if (openRef.current === "bell") closeBell(); else setOpen(null);
    };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  // Use actual user info from store
  const user = ui.user || { name: "User", role: "Unknown", branch: ui.plant || "Branch" };

  // Branch-restricted users only see their allowed branches in the switcher
  const branchAccess = user.branch_access || { all_branches: true, allowed_branches: [] };
  const allowedPlants = (data.plants || []).filter(
    (p) => p.status === "Active" && (branchAccess.all_branches || (branchAccess.allowed_branches || []).includes(p.id))
  );
  const plant = allowedPlants.find((p) => p.id === ui.plant) || allowedPlants[0] || data.plants.find((p) => p.id === ui.plant) || data.plants[0] || { id: ui.plant, name: "Manufacturing Plant 01", location: "Vadodara" };
  const toggle = (k) => {
    if (k === "bell") {
      if (open === "bell" && !bellClosing) return closeBell();
      if (bellClosing) { clearTimeout(closeTimer.current); setBellClosing(false); return; }
    }
    setOpen(open === k ? null : k);
  };
  const go = (to) => { setOpen(null); nav(to); };

  const initials = user.name
    .split(" ")
    .map((s) => s[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <header className="header">
      <Factory className="hdr-factory" variant="top" />
      {onMenu && <button className="hamburger" aria-label="Toggle navigation menu" onClick={onMenu}><Icon name="Menu" size={22} /></button>}
      <div className="hdr-title">
        <h1>Inventory Management System</h1>
        <p>Manufacturing Plant Inventory &amp; Warehouse Operations</p>
      </div>
      <div className="hdr-right">
      <div className="plant" data-pop onClick={() => toggle("plant")}>
        <Icon name="Factory" size={16} color="#6ea8ff" /><span>{plant.name}</span><Icon name="ChevronDown" size={14} />
        {open === "plant" && (
          <div className="dd" style={{ left: 0, top: 36, width: 230 }} onClick={(e) => e.stopPropagation()}>
            {allowedPlants.map((p) => (
              <div key={p.id} className="dd-item" onClick={() => { setUi("plant", p.id); setOpen(null); notify(`Plant changed to ${p.name}`); }}>
                <span style={{ flex: 1 }}>{p.name}<small style={{ display: "block", color: "#9fb2d3" }}>{p.location}</small></span>
                {p.id === plant.id && <Icon name="Check" size={14} color="#f59a1f" />}
              </div>
            ))}
          </div>
        )}
      </div>
      <SearchBar open={open === "search"} setOpen={setOpen} />
      <div className="bell" data-pop onClick={() => toggle("bell")}>
        <Icon name="Bell" size={20} />{!ui.read && <i />}
        {(open === "bell" || bellClosing) && <div onClick={(e) => e.stopPropagation()}><NotificationPanel go={go} closing={bellClosing} /></div>}
      </div>
      <div className="user" data-pop onClick={() => toggle("user")}>
        <div className="avatar">{initials}</div>
        <div><b>{user.name}</b><small>{user.role}</small></div>
        <Icon name="ChevronDown" size={13} />
        {open === "user" && (
          <div className="dd" style={{ left: 0, top: 44, width: 170 }} onClick={(e) => e.stopPropagation()}>
            <div className="dd-item" onClick={() => { setOpen(null); setProfile(true); }}><Icon name="User" size={14} />Profile</div>
            <div className="dd-item" onClick={() => go("/admin?tab=settings")}><Icon name="Settings" size={14} />Settings</div>
          </div>
        )}
      </div>
      </div>
      {profile && (
        <Modal title="My profile" onClose={() => setProfile(false)} footer={<button className="btn primary" onClick={() => setProfile(false)}>Close</button>}>
          <dl className="dl">
            {[["Name", user.name], ["Role", user.role], ["Email", user.email], ["Branch", plant.name]].map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
          </dl>
        </Modal>
      )}
    </header>
  );
}
