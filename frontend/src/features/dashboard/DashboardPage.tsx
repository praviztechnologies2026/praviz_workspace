import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  Briefcase,
  LifeBuoy,
  ListTodo,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/api/client";
import { formatDate, formatDateTime, humanize } from "@/lib/utils";
import { PriorityBadge, StatusBadge } from "@/components/shared/Badges";
import { useAuth } from "@/store/AuthContext";

const CHART_COLORS = ["#2563EB", "#7C3AED", "#059669", "#D97706", "#DC2626", "#0891B2", "#64748B"];

export function DashboardPage() {
  const { user } = useAuth();
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: async () => (await api.get("/dashboard/summary")).data,
  });

  if (isLoading) {
    return <div className="p-8 text-sm text-muted-foreground">Loading dashboard...</div>;
  }

  const kpis = data?.kpis || {};
  const domains = data?.founder_domains || {};
  const statusData = (data?.charts?.tasks_by_status || []).map((d: any) => ({
    name: humanize(d.status),
    count: d.count,
  }));
  const priorityData = (data?.charts?.tasks_by_priority || []).map((d: any) => ({
    name: humanize(d.priority),
    value: d.count,
  }));

  const cards = [
    { label: "Total Tasks", value: kpis.total_tasks ?? 0, icon: ListTodo, tone: "text-blue-600" },
    { label: "In Progress", value: kpis.in_progress ?? 0, icon: Clock, tone: "text-sky-600" },
    { label: "Completed", value: kpis.completed_tasks ?? 0, icon: CheckCircle2, tone: "text-emerald-600" },
    { label: "Overdue Tasks", value: kpis.overdue_tasks ?? 0, icon: AlertTriangle, tone: "text-red-600" },
    { label: "Open Issues", value: kpis.open_tickets ?? 0, icon: LifeBuoy, tone: "text-purple-600" },
    { label: "Active Team", value: kpis.active_members ?? 0, icon: Users, tone: "text-indigo-600" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Welcome, {user?.full_name?.split(" ")[0]}
          </h1>
          <p className="text-sm text-muted-foreground">
            PRAVIZ — Company Establishment &amp; Operations Overview
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/tasks/new"
            className="h-9 px-3.5 rounded-lg bg-primary text-primary-foreground text-sm font-medium inline-flex items-center"
          >
            + Create Task
          </Link>
          <Link
            to="/issues/new"
            className="h-9 px-3.5 rounded-lg border bg-card text-sm font-medium inline-flex items-center hover:bg-muted"
          >
            + Log Issue
          </Link>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        {cards.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="rounded-xl border bg-card p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-muted-foreground">{label}</span>
              <Icon className={`h-4 w-4 ${tone}`} />
            </div>
            <div className="mt-2 text-2xl font-bold">{value}</div>
          </div>
        ))}
      </div>

      {/* Founder Operational Domains */}
      <div className="grid md:grid-cols-2 gap-4">
        <div className="rounded-xl border bg-card p-5 shadow-sm flex items-start justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-600 uppercase tracking-wider">
              <Cpu className="h-3.5 w-3.5" /> Technical Operations
            </div>
            <h3 className="mt-1.5 text-lg font-bold">{domains.cto?.name || "Syed Zaid Ali"}</h3>
            <p className="text-xs text-muted-foreground">Co-Founder &amp; CTO &bull; IT Infra, Website, Domain, Hosting, Bugs</p>
          </div>
          <div className="text-right">
            <div className="text-2xl font-bold text-blue-600">{domains.cto?.task_count ?? 0}</div>
            <div className="text-[11px] text-muted-foreground">tasks</div>
          </div>
        </div>
        <div className="rounded-xl border bg-card p-5 shadow-sm flex items-start justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-600 uppercase tracking-wider">
              <Briefcase className="h-3.5 w-3.5" /> Business Operations
            </div>
            <h3 className="mt-1.5 text-lg font-bold">{domains.coo?.name || "Pranjal Joshi"}</h3>
            <p className="text-xs text-muted-foreground">Co-Founder &amp; COO &bull; Registration, Legal, Banking, Tax, Launch</p>
          </div>
          <div className="text-right">
            <div className="text-2xl font-bold text-emerald-600">{domains.coo?.task_count ?? 0}</div>
            <div className="text-[11px] text-muted-foreground">tasks</div>
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 rounded-xl border bg-card p-5 shadow-sm">
          <h3 className="font-semibold text-sm mb-4">Tasks by Status</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={statusData}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#2563EB" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border bg-card p-5 shadow-sm">
          <h3 className="font-semibold text-sm mb-4">Tasks by Priority</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={priorityData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={80} paddingAngle={3}>
                  {priorityData.map((_: any, i: number) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Upcoming Tasks & Activity */}
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="rounded-xl border bg-card p-5 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-semibold text-sm">Upcoming Deadlines</h3>
            <Link to="/tasks" className="text-xs text-primary hover:underline">
              View all
            </Link>
          </div>
          <div className="divide-y">
            {(data?.upcoming_tasks || []).length === 0 && (
              <p className="py-6 text-sm text-muted-foreground text-center">No upcoming deadlines yet.</p>
            )}
            {(data?.upcoming_tasks || []).map((t: any) => (
              <Link
                key={t.id}
                to={`/tasks/${t.id}`}
                className="flex items-center justify-between py-2.5 hover:bg-muted/50 px-2 rounded-lg transition"
              >
                <div className="min-w-0">
                  <div className="text-xs font-mono text-muted-foreground">{t.task_code}</div>
                  <div className="text-sm font-medium truncate">{t.title}</div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <PriorityBadge priority={t.priority} />
                  <span className="text-xs text-muted-foreground">{formatDate(t.due_date)}</span>
                </div>
              </Link>
            ))}
          </div>
        </div>

        <div className="rounded-xl border bg-card p-5 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-semibold text-sm">Recent Activity</h3>
            <Link to="/reports" className="text-xs text-primary hover:underline">
              Audit log
            </Link>
          </div>
          <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
            {(data?.recent_activity || []).length === 0 && (
              <p className="py-6 text-sm text-muted-foreground text-center">No activity logged yet.</p>
            )}
            {(data?.recent_activity || []).map((a: any) => (
              <div key={a.id} className="flex items-start justify-between gap-3 text-sm">
                <div>
                  <span className="font-medium">{a.actor_name}</span>{" "}
                  <span className="text-muted-foreground">{a.summary || a.action}</span>
                </div>
                <StatusBadge status={a.entity_type || "system"} className="shrink-0 text-[10px]" />
              </div>
            ))}
            {(data?.recent_activity || []).length > 0 && (
              <p className="text-[11px] text-muted-foreground pt-1">
                Latest event: {formatDateTime(data.recent_activity[0].created_at)}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
