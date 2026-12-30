import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AlertCircle, Plus, Search } from "lucide-react";
import { api } from "@/api/client";
import { formatDate, humanize } from "@/lib/utils";
import { PriorityBadge, StatusBadge } from "@/components/shared/Badges";
import type { Category, TicketItem, TicketStatus } from "@/types";

const TICKET_STATUSES: TicketStatus[] = [
  "open",
  "triaged",
  "assigned",
  "in_progress",
  "waiting",
  "escalated",
  "resolved",
  "closed",
  "reopened",
];

export function IssueDeskPage() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [categoryId, setCategoryId] = useState("");

  const { data: categories } = useQuery<Category[]>({
    queryKey: ["ticket-categories"],
    queryFn: async () => (await api.get("/ticket-categories")).data,
  });

  const { data, isLoading } = useQuery({
    queryKey: ["tickets", search, status, priority, categoryId],
    queryFn: async () =>
      (
        await api.get("/tickets", {
          params: {
            search: search || undefined,
            status: status || undefined,
            priority: priority || undefined,
            category_id: categoryId || undefined,
            page_size: 50,
          },
        })
      ).data,
  });

  const items: TicketItem[] = data?.items || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Issue Desk</h1>
          <p className="text-sm text-muted-foreground">
            Track bugs, domain/hosting, legal, banking, and operational issues.
          </p>
        </div>
        <Link
          to="/issues/new"
          className="h-9 px-4 rounded-lg bg-primary text-primary-foreground text-sm font-medium inline-flex items-center gap-1.5"
        >
          <Plus className="h-4 w-4" /> Log Issue
        </Link>
      </div>

      <div className="rounded-xl border bg-card p-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
        <div className="relative">
          <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search issue code or title..."
            className="w-full h-9 pl-9 pr-3 rounded-lg border bg-background text-sm"
          />
        </div>
        <select value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className="h-9 px-2.5 rounded-lg border bg-background text-sm">
          <option value="">All Categories</option>
          {(categories || []).map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="h-9 px-2.5 rounded-lg border bg-background text-sm">
          <option value="">All Statuses</option>
          {TICKET_STATUSES.map((s) => (
            <option key={s} value={s}>{humanize(s)}</option>
          ))}
        </select>
        <select value={priority} onChange={(e) => setPriority(e.target.value)} className="h-9 px-2.5 rounded-lg border bg-background text-sm">
          <option value="">All Priorities</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="critical">Critical</option>
        </select>
      </div>

      <div className="rounded-xl border bg-card overflow-x-auto shadow-sm">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 border-b text-xs uppercase tracking-wider text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Issue</th>
              <th className="text-left px-4 py-3">Category</th>
              <th className="text-left px-4 py-3">Priority</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-left px-4 py-3">Assignees</th>
              <th className="text-left px-4 py-3">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {isLoading && (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-muted-foreground">Loading issues...</td></tr>
            )}
            {!isLoading && items.length === 0 && (
              <tr><td colSpan={6} className="px-4 py-10 text-center text-muted-foreground">No issues logged yet.</td></tr>
            )}
            {items.map((t) => (
              <tr key={t.id} className="hover:bg-muted/40 transition">
                <td className="px-4 py-3">
                  <div className="flex items-center gap-1.5">
                    {t.is_escalated && <AlertCircle className="h-3.5 w-3.5 text-red-600 shrink-0" />}
                    <Link to={`/issues/${t.id}`} className="font-medium hover:text-primary">{t.title}</Link>
                  </div>
                  <div className="text-xs font-mono text-muted-foreground">{t.ticket_code}</div>
                </td>
                <td className="px-4 py-3 text-xs">{t.category?.name || "—"}</td>
                <td className="px-4 py-3"><PriorityBadge priority={t.priority} /></td>
                <td className="px-4 py-3"><StatusBadge status={t.status} /></td>
                <td className="px-4 py-3 text-xs text-muted-foreground">
                  {t.assignees.length > 0 ? t.assignees.map((a) => a.full_name).join(", ") : "Unassigned"}
                </td>
                <td className="px-4 py-3 text-xs">{formatDate(t.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
