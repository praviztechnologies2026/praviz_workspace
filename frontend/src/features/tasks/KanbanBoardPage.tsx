import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api, extractErrorMessage } from "@/api/client";
import { formatDate, humanize } from "@/lib/utils";
import { PriorityBadge } from "@/components/shared/Badges";
import type { TaskItem, TaskStatus } from "@/types";

const COLUMNS: TaskStatus[] = [
  "assigned",
  "in_progress",
  "on_hold",
  "under_review",
  "revision_required",
  "completed",
];

export function KanbanBoardPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["tasks", "kanban"],
    queryFn: async () => (await api.get("/tasks", { params: { scope: "all", page_size: 200 } })).data,
  });

  const tasks: TaskItem[] = data?.items || [];

  const moveTask = async (taskId: string, nextStatus: TaskStatus) => {
    try {
      await api.patch(`/tasks/${taskId}`, { status: nextStatus });
      toast.success(`Moved to ${humanize(nextStatus)}`);
      qc.invalidateQueries({ queryKey: ["tasks"] });
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  if (isLoading) return <div className="p-8 text-sm text-muted-foreground">Loading board...</div>;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Kanban Board</h1>
          <p className="text-sm text-muted-foreground">Track and transition tasks across workflow stages.</p>
        </div>
        <Link
          to="/tasks/new"
          className="h-9 px-4 rounded-lg bg-primary text-primary-foreground text-sm font-medium inline-flex items-center"
        >
          + New Task
        </Link>
      </div>

      <div className="flex gap-4 overflow-x-auto pb-4">
        {COLUMNS.map((col) => {
          const colTasks = tasks.filter((t) => t.status === col);
          return (
            <div
              key={col}
              className="w-72 shrink-0 rounded-xl border bg-muted/40 p-3 flex flex-col gap-3 min-h-[420px]"
            >
              <div className="flex items-center justify-between px-1">
                <span className="text-xs font-bold uppercase tracking-wider">{humanize(col)}</span>
                <span className="text-xs rounded-full bg-background border px-2 py-0.5 font-medium">
                  {colTasks.length}
                </span>
              </div>

              <div className="space-y-2.5 flex-1">
                {colTasks.map((t) => (
                  <div key={t.id} className="rounded-lg border bg-card p-3 shadow-sm space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] font-mono text-muted-foreground">{t.task_code}</span>
                      <PriorityBadge priority={t.priority} />
                    </div>
                    <Link to={`/tasks/${t.id}`} className="block text-sm font-medium hover:text-primary leading-snug">
                      {t.title}
                    </Link>
                    <div className="text-[11px] text-muted-foreground">
                      Due: {formatDate(t.due_date)}
                    </div>
                    <select
                      value={t.status}
                      onChange={(e) => moveTask(t.id, e.target.value as TaskStatus)}
                      className="w-full h-7 text-[11px] px-2 rounded border bg-background"
                    >
                      {COLUMNS.map((opt) => (
                        <option key={opt} value={opt}>
                          Move → {humanize(opt)}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
                {colTasks.length === 0 && (
                  <div className="text-xs text-muted-foreground text-center py-8 border border-dashed rounded-lg">
                    No tasks
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
