import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { api } from "@/api/client";
import { formatDate, humanize } from "@/lib/utils";
import { PriorityBadge, StatusBadge } from "@/components/shared/Badges";
import type { Category, TaskItem, TaskStatus } from "@/types";

const TASK_STATUSES: TaskStatus[] = [
  "draft",
  "assigned",
  "accepted",
  "in_progress",
  "on_hold",
  "under_review",
  "revision_required",
  "completed",
  "closed",
  "cancelled",
];

export function TasksListPage({ scope }: { scope: "my" | "all" }) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [overdue, setOverdue] = useState(false);
  const [page, setPage] = useState(1);

  const { data: categories } = useQuery<Category[]>({
    queryKey: ["task-categories"],
    queryFn: async () => (await api.get("/task-categories")).data,
  });

  const { data, isLoading } = useQuery({
    queryKey: ["tasks", scope, search, status, priority, categoryId, overdue, page],
    queryFn: async () =>
      (
        await api.get("/tasks", {
          params: {
            scope,
            search: search || undefined,
            status: status || undefined,
            priority: priority || undefined,
            category_id: categoryId || undefined,
            overdue: overdue || undefined,
            page,
            page_size: 20,
          },
        })
      ).data,
  });

  const items: TaskItem[] = data?.items || [];
  const total: number = data?.total || 0;
  const totalPages = Math.max(1, Math.ceil(total / 20));

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            {scope === "my" ? "My Tasks" : "All Tasks"}
          </h1>
          <p className="text-sm text-muted-foreground">
            {total} task{total === 1 ? "" : "s"} found
          </p>
        </div>
        <Link
          to="/tasks/new"
          className="h-9 px-4 rounded-lg bg-primary text-primary-foreground text-sm font-medium inline-flex items-center gap-1.5"
        >
          <Plus className="h-4 w-4" /> Create Task
        </Link>
      </div>

      {/* Filters */}
      <div className="rounded-xl border bg-card p-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
        <div className="relative lg:col-span-2">
          <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by code or title..."
            className="w-full h-9 pl-9 pr-3 rounded-lg border bg-background text-sm"
          />
        </div>
        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          className="h-9 px-2.5 rounded-lg border bg-background text-sm"
        >
          <option value="">All Statuses</option>
          {TASK_STATUSES.map((s) => (
            <option key={s} value={s}>
              {humanize(s)}
            </option>
          ))}
        </select>
        <select
          value={priority}
          onChange={(e) => {
            setPriority(e.target.value);
            setPage(1);
          }}
          className="h-9 px-2.5 rounded-lg border bg-background text-sm"
        >
          <option value="">All Priorities</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="critical">Critical</option>
        </select>
        <select
          value={categoryId}
          onChange={(e) => {
            setCategoryId(e.target.value);
            setPage(1);
          }}
          className="h-9 px-2.5 rounded-lg border bg-background text-sm"
        >
          <option value="">All Categories</option>
          {(categories || []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <label className="inline-flex items-center gap-2 text-sm px-2 cursor-pointer">
          <input
            type="checkbox"
            checked={overdue}
            onChange={(e) => {
              setOverdue(e.target.checked);
              setPage(1);
            }}
            className="rounded border"
          />
          Overdue only
        </label>
      </div>

      {/* Table */}
      <div className="rounded-xl border bg-card overflow-x-auto shadow-sm">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 border-b text-xs uppercase tracking-wider text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Task</th>
              <th className="text-left px-4 py-3">Category</th>
              <th className="text-left px-4 py-3">Priority</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-left px-4 py-3">Assignees</th>
              <th className="text-left px-4 py-3">Due Date</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {isLoading && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-muted-foreground">
                  Loading tasks...
                </td>
              </tr>
            )}
            {!isLoading && items.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-muted-foreground">
                  No tasks match your filters.
                </td>
              </tr>
            )}
            {items.map((t) => (
              <tr key={t.id} className="hover:bg-muted/40 transition">
                <td className="px-4 py-3">
                  <Link to={`/tasks/${t.id}`} className="font-medium hover:text-primary">
                    {t.title}
                  </Link>
                  <div className="text-xs font-mono text-muted-foreground">{t.task_code}</div>
                </td>
                <td className="px-4 py-3 text-xs">{t.category?.name || "—"}</td>
                <td className="px-4 py-3">
                  <PriorityBadge priority={t.priority} />
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={t.status} />
                </td>
                <td className="px-4 py-3 text-xs text-muted-foreground">
                  {t.assignees.length > 0
                    ? t.assignees.map((a) => a.full_name).join(", ")
                    : "Unassigned"}
                </td>
                <td className={`px-4 py-3 text-xs ${t.is_overdue ? "text-red-600 font-semibold" : ""}`}>
                  {formatDate(t.due_date)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-end gap-2 text-sm">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="h-8 px-3 rounded-lg border disabled:opacity-50"
          >
            Prev
          </button>
          <span className="text-muted-foreground">
            Page {page} of {totalPages}
          </span>
          <button
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            className="h-8 px-3 rounded-lg border disabled:opacity-50"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
