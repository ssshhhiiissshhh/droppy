import { NavLink } from "react-router-dom";

interface TabDef {
  to: string;
  label: string;
  icon: React.ReactNode;
}

const ListIcon = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-6 h-6">
    <line x1="9" y1="6" x2="20" y2="6" />
    <line x1="9" y1="12" x2="20" y2="12" />
    <line x1="9" y1="18" x2="20" y2="18" />
    <circle cx="5" cy="6" r="1.5" />
    <circle cx="5" cy="12" r="1.5" />
    <circle cx="5" cy="18" r="1.5" />
  </svg>
);

const UserIcon = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-6 h-6">
    <circle cx="12" cy="8" r="4" />
    <path d="M4 21c0-4.4 3.6-8 8-8s8 3.6 8 8" />
  </svg>
);

const BellIcon = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-6 h-6">
    <path d="M6 10a6 6 0 1 1 12 0v4l1.5 3h-15L6 14v-4z" />
    <path d="M10 20a2 2 0 0 0 4 0" />
  </svg>
);

const tabs: TabDef[] = [
  { to: "/", label: "Список", icon: ListIcon },
  { to: "/profile", label: "Профиль", icon: UserIcon },
  { to: "/settings", label: "Уведомления", icon: BellIcon },
];

export function BottomTabs() {
  return (
    <nav className="flex border-t border-tg-secondary-bg bg-tg-bg pb-safe">
      {tabs.map((tab) => (
        <NavLink
          key={tab.to}
          to={tab.to}
          end={tab.to === "/"}
          className={({ isActive }) =>
            `flex-1 flex flex-col items-center gap-0.5 py-2 text-[10px] ${
              isActive ? "text-tg-link" : "text-tg-hint"
            }`
          }
        >
          {tab.icon}
          {tab.label}
        </NavLink>
      ))}
    </nav>
  );
}
