import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/api/client";
import { formatDateTime } from "@/lib/utils";
import { useAuth } from "@/store/AuthContext";

export function ReportsPage() {
  const { hasPermission } = useAuth();

  const { data: report } = useQuery({
    queryKey: ["reports", "overview"],
    queryFn: async () => (await api.get("/reports/overview")).data,
    enabled: hasPermission("reports:view"),
  });

  const { data: audit = [] } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: async () => (await api.get("/audit-logs?limit=50")).data,
    enabled: hasPermission("audit:view"),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Reports &amp; Activity History</h1>
        <p className="text-sm text-muted-foreground">Team workload, issue distribution, and audit trail.</p>
      </div>

      {hasPermission("reports:view") && report && (
        <>
          <div className="rounded-xl border bg-card p-5 shadow-sm">
            <h3 className="font-semibold text-sm mb-3">Team Workload</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="border-b text-xs uppercase text-muted-foreground">
                  <tr>
                    <th className="text-left py-2">Member</th>
                    <th className="text-right py-2">Open</th>
                    <th className="text-right py-2">Overdue</th>
                    <th className="text-right py-2">Completed</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {(report.workload || []).map((w: any) => (
                    <tr key={w.user_id}>
                      <td className="py-2.5">
                        <div className="font-medium">{w.full_name}</div>
                        <div className="text-xs text-muted-foreground">{w.designation || "—"}</div>
                      </td>
                      <td className="text-right font-mono">{w.open_tasks}</td>
                      <td className="text-right font-mono text-red-600">{w.overdue_tasks}</td>
                      <td className="text-right font-mono text-emerald-600">{w.completed_tasks}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border bg-card p-5 shadow-sm">
            <h3 className="font-semibold text-sm mb-4">Issues by Category</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={report.tickets_by_category || []}>
                  <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                  <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#7C3AED" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}

      {hasPermission("audit:view") && (
        <div className="rounded-xl border bg-card p-5 shadow-sm space-y-3">
          <h3 className="font-semibold text-sm">Audit History</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="border-b uppercase text-muted-foreground">
                <tr>
                  <th className="text-left py-2">Time</th>
                  <th className="text-left py-2">Actor</th>
                  <th className="text-left py-2">Action</th>
                  <th className="text-left py-2">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {audit.map((a: any) => (
                  <tr key={a.id}>
                    <td className="py-2 pr-3 whitespace-nowrap text-muted-foreground">{formatDateTime(a.created_at)}</td>
                    <td className="py-2 pr-3 font-medium">{a.actor_name}</td>
                    <td className="py-2 pr-3 font-mono">{a.action}</td>
                    <td className="py-2 text-muted-foreground">{a.summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
