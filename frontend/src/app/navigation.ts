import {
  Atom,
  FlaskConical,
  GitCompareArrows,
  History,
  LayoutDashboard,
  Settings,
  Table2,
  type LucideIcon,
} from "lucide-react";

export interface Section {
  path: string;
  label: string;
  icon: LucideIcon;
}

export const SECTIONS: Section[] = [
  { path: "/", label: "Overview", icon: LayoutDashboard },
  { path: "/data", label: "Data Explorer", icon: Table2 },
  { path: "/algorithms", label: "Algorithm Lab", icon: FlaskConical },
  { path: "/visual", label: "Visual Lab", icon: Atom },
  { path: "/compare", label: "Comparison Studio", icon: GitCompareArrows },
  { path: "/history", label: "Experiment History", icon: History },
  { path: "/settings", label: "Settings", icon: Settings },
];
