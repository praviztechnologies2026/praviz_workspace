import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  Bell,
  Calendar,
  CheckSquare,
  FolderKanban,
  LayoutDashboard,
  LifeBuoy,
  ListTodo,
  LogOut,
  Menu,
  Moon,
  Plus,
  Settings,
  Sun,
  User,
  Users,
  X,
} from "lucide-react";
import { api } from "@/api/client";
import { useAuth } from "@/store/AuthContext";
import { useTheme } from "@/store/ThemeContext";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/tasks/my", label: "My Tasks", icon: CheckSquare },
  { to: "/tasks", label: "All Tasks", icon: ListTodo, end: true },
  { to: "/kanban", label: "Kanban Board", icon: FolderKanban },
  { to: "/calendar", label: "Calendar", icon: Calendar },
  { to: "/issues", label: "Issue Desk", icon: LifeBuoy, end: true },
  { to: "/team", label: "Team", icon: Users },
  { to: "/reports", label: "Reports", icon: BarChart3 },
  { to: "/notifications", label: "Notifications", icon: Bell },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppLayout() {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const { data: notifData } = useQuery({
    queryKey: ["notifications", "badge"],
    queryFn: async () => (await api.get("/notifications?limit=5")).data,
    refetchInterval: 30000,
  });

  const unreadCount = notifData?.unread_count ?? 0;

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex">
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 w-64 bg-card border-r flex flex-col transition-transform duration-200 lg:static lg:translate-x-0",
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="h-16 px-5 border-b flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-primary text-primary-foreground flex items-center justify-center font-bold text-sm shadow-sm">
              PW
            </div>
            <div className="leading-tight">
              <div className="font-bold text-sm tracking-tight">PRAVIZ</div>
              <div className="text-[11px] text-muted-foreground">WORKSPACE</div>
            </div>
          </div>
          <button
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden p-1.5 rounded-md hover:bg-muted"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-3">
          <button
            onClick={() => {
              setSidebarOpen(false);
              navigate("/tasks/new");
            }}
            className="w-full h-9 rounded-lg bg-primary text-primary-foreground text-sm font-medium flex items-center justify-center gap-1.5 hover:opacity-90 transition"
          >
            <Plus className="h-4 w-4" /> New Task
          </button>
        </div>

        <nav className="flex-1 px-3 py-1 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                cn(
                  "flex items-center justify-between px-3 py-2 rounded-lg text-sm font-medium transition-colors",
                  isActive
                    ? "bg-primary/10 text-primary"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground"
                )
              }
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4" />
                {label}
              </span>
              {label === "Notifications" && unreadCount > 0 && (
                <span className="rounded-full bg-primary text-primary-foreground text-[10px] font-bold px-1.5 py-0.5">
                  {unreadCount}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t space-y-2">
          <NavLink
            to="/profile"
            onClick={() => setSidebarOpen(false)}
            className="flex items-center gap-2.5 px-2.5 py-2 rounded-lg hover:bg-muted transition"
          >
            <div className="h-8 w-8 rounded-full bg-primary/15 text-primary flex items-center justify-center text-xs font-bold shrink-0">
              {user?.full_name?.slice(0, 2).toUpperCase() || "U"}
            </div>
            <div className="min-w-0 flex-1 leading-tight">
              <div className="text-sm font-medium truncate">{user?.full_name}</div>
              <div className="text-[11px] text-muted-foreground truncate">
                {user?.designation || user?.roles?.[0]}
              </div>
            </div>
          </NavLink>
          <p className="text-[10px] text-center text-muted-foreground px-2">
            Work Smart. Learn Better. Grow Together.
          </p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 bg-card/80 backdrop-blur border-b px-4 lg:px-6 flex items-center justify-between sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg hover:bg-muted"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="hidden sm:inline text-xs font-medium text-muted-foreground">
              PRAVIZ Technologies Pvt. Ltd.
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => navigate("/issues/new")}
              className="hidden sm:inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border text-xs font-medium hover:bg-muted transition"
            >
              <LifeBuoy className="h-3.5 w-3.5" /> Log Issue
            </button>
            <button
              onClick={() => navigate("/notifications")}
              className="relative p-2 rounded-lg hover:bg-muted transition"
              title="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-red-500" />
              )}
            </button>
            <button
              onClick={toggleTheme}
              className="p-2 rounded-lg hover:bg-muted transition"
              title="Toggle theme"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button
              onClick={() => navigate("/profile")}
              className="p-2 rounded-lg hover:bg-muted transition"
              title="Profile"
            >
              <User className="h-4 w-4" />
            </button>
            <button
              onClick={handleLogout}
              className="p-2 rounded-lg hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950 transition"
              title="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
