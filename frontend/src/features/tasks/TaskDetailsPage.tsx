import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { Check, Clock, Download, Paperclip, Send, Trash2 } from "lucide-react";
import { api, extractErrorMessage } from "@/api/client";
import { formatBytes, formatDate, formatDateTime, humanize } from "@/lib/utils";
import { PriorityBadge, StatusBadge } from "@/components/shared/Badges";
import { useAuth } from "@/store/AuthContext";
import type { TaskDetail, TaskStatus } from "@/types";

const STATUS_OPTIONS: TaskStatus[] = [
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

export function TaskDetailsPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { hasPermission } = useAuth();

  const [comment, setComment] = useState("");
  const [checklistTitle, setChecklistTitle] = useState("");
  const [reviewNote, setReviewNote] = useState("");
  const [minutes, setMinutes] = useState("60");
  const [workDesc, setWorkDesc] = useState("");

  const { data: task, isLoading } = useQuery<TaskDetail>({
    queryKey: ["task", id],
    queryFn: async () => (await api.get(`/tasks/${id}`)).data,
    enabled: Boolean(id),
  });

  const refresh = () => qc.invalidateQueries({ queryKey: ["task", id] });

  const updateStatus = async (status: string) => {
    try {
      await api.patch(`/tasks/${id}`, { status });
      toast.success(`Status updated to ${humanize(status)}`);
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleApprove = async () => {
    try {
      await api.post(`/tasks/${id}/approve`, { note: reviewNote || "Approved" });
      setReviewNote("");
      toast.success("Task approved & completed");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleRevision = async () => {
    try {
      await api.post(`/tasks/${id}/request-revision`, { note: reviewNote || "Revision required." });
      setReviewNote("");
      toast.success("Revision requested");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleAddComment = async (e: FormEvent) => {
    e.preventDefault();
    if (!comment.trim()) return;
    try {
      await api.post(`/tasks/${id}/comments`, { body: comment });
      setComment("");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleAddChecklist = async (e: FormEvent) => {
    e.preventDefault();
    if (!checklistTitle.trim()) return;
    try {
      await api.post(`/tasks/${id}/checklists`, { title: checklistTitle });
      setChecklistTitle("");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const toggleChecklist = async (itemId: string, is_completed: boolean) => {
    await api.patch(`/tasks/${id}/checklists/${itemId}`, { is_completed });
    refresh();
  };

  const handleUpload = async (file?: File) => {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      await api.post(`/tasks/${id}/attachments`, form);
      toast.success("Attachment uploaded");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleDownload = async (attachmentId: string, filename: string) => {
    try {
      const res = await api.get(`/tasks/${id}/attachments/${attachmentId}/download`, {
        responseType: "blob",
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast.error(extractErrorMessage(err, "Failed to download attachment."));
    }
  };

  const handleTimeLog = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.post(`/tasks/${id}/time-logs`, {
        minutes_spent: Number(minutes),
        work_date: new Date().toISOString().slice(0, 10),
        description: workDesc || undefined,
      });
      setWorkDesc("");
      toast.success("Time logged");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleArchive = async () => {
    try {
      await api.post(`/tasks/${id}/archive`);
      toast.success("Task archived");
      navigate("/tasks");
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  if (isLoading || !task) {
    return <div className="p-8 text-sm text-muted-foreground">Loading task details...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-mono text-muted-foreground">
            <span>{task.task_code}</span>
            <span>&bull;</span>
            <span>{task.project?.name}</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight mt-1">{task.title}</h1>
          <div className="flex flex-wrap items-center gap-2 mt-2">
            <StatusBadge status={task.status} />
            <PriorityBadge priority={task.priority} />
            {task.category && (
              <span className="text-xs px-2.5 py-0.5 rounded-full border">{task.category.name}</span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={task.status}
            onChange={(e) => updateStatus(e.target.value)}
            className="h-9 px-3 rounded-lg border bg-card text-sm"
          >
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
          {hasPermission("tasks:archive") && (
            <button
              onClick={handleArchive}
              className="h-9 px-3 rounded-lg border text-sm text-red-600 hover:bg-red-50 dark:hover:bg-red-950 inline-flex items-center gap-1"
            >
              <Trash2 className="h-3.5 w-3.5" /> Archive
            </button>
          )}
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Main Column */}
        <div className="lg:col-span-2 space-y-6">
          <div className="rounded-xl border bg-card p-5">
            <h3 className="font-semibold text-sm mb-2">Description</h3>
            <p className="text-sm text-muted-foreground whitespace-pre-wrap">
              {task.description || "No description provided."}
            </p>
          </div>

          {/* Checklists */}
          <div className="rounded-xl border bg-card p-5 space-y-3">
            <h3 className="font-semibold text-sm">Checklist</h3>
            <div className="space-y-2">
              {task.checklists.map((c) => (
                <label key={c.id} className="flex items-center gap-2.5 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    checked={c.is_completed}
                    onChange={(e) => toggleChecklist(c.id, e.target.checked)}
                    className="rounded border"
                  />
                  <span className={c.is_completed ? "line-through text-muted-foreground" : ""}>
                    {c.title}
                  </span>
                </label>
              ))}
            </div>
            <form onSubmit={handleAddChecklist} className="flex gap-2">
              <input
                value={checklistTitle}
                onChange={(e) => setChecklistTitle(e.target.value)}
                placeholder="Add checklist item..."
                className="flex-1 h-9 px-3 rounded-lg border bg-background text-sm"
              />
              <button className="h-9 px-3 rounded-lg bg-primary text-primary-foreground text-xs font-medium">
                Add
              </button>
            </form>
          </div>

          {/* Attachments */}
          <div className="rounded-xl border bg-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-sm flex items-center gap-1.5">
                <Paperclip className="h-4 w-4" /> Attachments ({task.attachments.length})
              </h3>
              <label className="h-8 px-3 rounded-lg border text-xs font-medium inline-flex items-center cursor-pointer hover:bg-muted">
                Upload File
                <input
                  type="file"
                  className="hidden"
                  onChange={(e) => handleUpload(e.target.files?.[0])}
                />
              </label>
            </div>
            <div className="space-y-2">
              {task.attachments.map((a) => (
                <div key={a.id} className="flex items-center justify-between text-xs border rounded-lg p-2.5">
                  <div>
                    <div className="font-medium">{a.original_filename}</div>
                    <div className="text-muted-foreground">
                      {formatBytes(a.file_size_bytes)} &bull; {a.uploaded_by_name}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDownload(a.id, a.original_filename)}
                    className="p-1.5 rounded hover:bg-muted"
                    title="Download"
                  >
                    <Download className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Comments */}
          <div className="rounded-xl border bg-card p-5 space-y-4">
            <h3 className="font-semibold text-sm">Comments ({task.comments.length})</h3>
            <div className="space-y-3">
              {task.comments.map((c) => (
                <div key={c.id} className="rounded-lg bg-muted/50 p-3 text-sm">
                  <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
                    <span className="font-semibold text-foreground">{c.author_name}</span>
                    <span>{formatDateTime(c.created_at)}</span>
                  </div>
                  <p className="whitespace-pre-wrap">{c.body}</p>
                </div>
              ))}
            </div>
            <form onSubmit={handleAddComment} className="flex gap-2">
              <input
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Write a comment..."
                className="flex-1 h-9 px-3 rounded-lg border bg-background text-sm"
              />
              <button className="h-9 px-3 rounded-lg bg-primary text-primary-foreground inline-flex items-center gap-1 text-xs font-medium">
                <Send className="h-3.5 w-3.5" /> Post
              </button>
            </form>
          </div>
        </div>

        {/* Sidebar Column */}
        <div className="space-y-4">
          <div className="rounded-xl border bg-card p-4 space-y-2.5 text-sm">
            <h3 className="font-semibold text-sm">Task Info</h3>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Created By</span>
              <span>{task.created_by?.full_name || "—"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Start Date</span>
              <span>{formatDate(task.start_date)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Due Date</span>
              <span className={task.is_overdue ? "text-red-600 font-semibold" : ""}>
                {formatDateTime(task.due_date)}
              </span>
            </div>
            <div>
              <div className="text-muted-foreground text-xs mb-1">Assignees</div>
              <div className="flex flex-wrap gap-1.5">
                {task.assignees.map((a) => (
                  <span key={a.id} className="text-xs px-2 py-0.5 rounded-full bg-muted">
                    {a.full_name}
                  </span>
                ))}
                {task.assignees.length === 0 && <span className="text-xs text-muted-foreground">Unassigned</span>}
              </div>
            </div>
          </div>

          {hasPermission("tasks:approve") && (
            <div className="rounded-xl border bg-card p-4 space-y-3">
              <h3 className="font-semibold text-sm">Approval &amp; Revision</h3>
              <textarea
                rows={2}
                value={reviewNote}
                onChange={(e) => setReviewNote(e.target.value)}
                placeholder="Reviewer feedback..."
                className="w-full p-2 rounded-lg border bg-background text-xs"
              />
              <div className="flex gap-2">
                <button
                  onClick={handleApprove}
                  className="flex-1 h-8 rounded-lg bg-emerald-600 text-white text-xs font-medium inline-flex items-center justify-center gap-1"
                >
                  <Check className="h-3.5 w-3.5" /> Approve
                </button>
                <button
                  onClick={handleRevision}
                  className="flex-1 h-8 rounded-lg bg-orange-600 text-white text-xs font-medium"
                >
                  Request Revision
                </button>
              </div>
            </div>
          )}

          {/* Time Logs */}
          <div className="rounded-xl border bg-card p-4 space-y-3">
            <h3 className="font-semibold text-sm flex items-center gap-1.5">
              <Clock className="h-4 w-4" /> Time Logs
            </h3>
            <form onSubmit={handleTimeLog} className="space-y-2">
              <div className="flex gap-2">
                <input
                  type="number"
                  min={1}
                  value={minutes}
                  onChange={(e) => setMinutes(e.target.value)}
                  className="w-20 h-8 px-2 rounded-lg border bg-background text-xs"
                  placeholder="Min"
                />
                <input
                  value={workDesc}
                  onChange={(e) => setWorkDesc(e.target.value)}
                  className="flex-1 h-8 px-2 rounded-lg border bg-background text-xs"
                  placeholder="Work note..."
                />
              </div>
              <button className="w-full h-8 rounded-lg border text-xs font-medium hover:bg-muted">
                Log Time
              </button>
            </form>
            <div className="space-y-1.5 max-h-36 overflow-y-auto text-xs">
              {task.time_logs.map((tl) => (
                <div key={tl.id} className="flex justify-between">
                  <span className="truncate">{tl.user_name}: {tl.description || "Work"}</span>
                  <span className="font-mono shrink-0">{tl.minutes_spent}m</span>
                </div>
              ))}
            </div>
          </div>

          {/* Linked Issues */}
          {task.linked_tickets.length > 0 && (
            <div className="rounded-xl border bg-card p-4 space-y-2">
              <h3 className="font-semibold text-sm">Linked Issues</h3>
              {task.linked_tickets.map((lt) => (
                <Link
                  key={lt.id}
                  to={`/issues/${lt.id}`}
                  className="block text-xs p-2 rounded border hover:bg-muted"
                >
                  <span className="font-mono text-muted-foreground">{lt.ticket_code}</span> — {lt.title}
                </Link>
              ))}
            </div>
          )}

          {/* Activity Timeline */}
          <div className="rounded-xl border bg-card p-4 space-y-2">
            <h3 className="font-semibold text-sm">Activity Timeline</h3>
            <div className="space-y-2 max-h-60 overflow-y-auto text-xs">
              {task.history.map((h) => (
                <div key={h.id} className="border-l-2 border-primary/30 pl-2.5 py-0.5">
                  <div className="font-medium">
                    {h.changed_by_name} &bull; {humanize(h.action)}
                  </div>
                  {h.to_status && h.from_status !== h.to_status && (
                    <div className="text-muted-foreground">
                      {humanize(h.from_status)} → {humanize(h.to_status)}
                    </div>
                  )}
                  {h.note && <div className="text-muted-foreground">{h.note}</div>}
                  <div className="text-[10px] text-muted-foreground">{formatDateTime(h.created_at)}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
