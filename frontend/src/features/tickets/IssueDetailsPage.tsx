import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2, Download, Lock, Paperclip, RotateCcw, Send } from "lucide-react";
import { api, extractErrorMessage } from "@/api/client";
import { formatBytes, formatDateTime, humanize } from "@/lib/utils";
import { PriorityBadge, StatusBadge } from "@/components/shared/Badges";
import { useAuth } from "@/store/AuthContext";
import type { TaskItem, TicketDetail, UserRef } from "@/types";

export function IssueDetailsPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const { hasPermission } = useAuth();

  const [comment, setComment] = useState("");
  const [isInternal, setIsInternal] = useState(false);
  const [resolution, setResolution] = useState("");
  const [escalateTo, setEscalateTo] = useState("");
  const [escalateReason, setEscalateReason] = useState("");
  const [reopenReason, setReopenReason] = useState("");
  const [linkTaskId, setLinkTaskId] = useState("");

  const { data: ticket, isLoading } = useQuery<TicketDetail>({
    queryKey: ["ticket", id],
    queryFn: async () => (await api.get(`/tickets/${id}`)).data,
    enabled: Boolean(id),
  });
  const { data: users } = useQuery<UserRef[]>({
    queryKey: ["users", "directory"],
    queryFn: async () => (await api.get("/users/directory")).data,
  });
  const { data: tasksData } = useQuery({
    queryKey: ["tasks", "link-options"],
    queryFn: async () => (await api.get("/tasks", { params: { scope: "all", page_size: 100 } })).data,
  });

  const refresh = () => qc.invalidateQueries({ queryKey: ["ticket", id] });

  const handleComment = async (e: FormEvent) => {
    e.preventDefault();
    if (!comment.trim()) return;
    try {
      await api.post(`/tickets/${id}/comments`, { body: comment, is_internal: isInternal });
      setComment("");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleResolve = async () => {
    if (!resolution.trim()) return toast.error("Enter resolution summary.");
    try {
      await api.post(`/tickets/${id}/resolve`, { resolution_summary: resolution });
      setResolution("");
      toast.success("Issue resolved");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleEscalate = async () => {
    if (!escalateTo || !escalateReason.trim()) return toast.error("Select recipient and reason.");
    try {
      await api.post(`/tickets/${id}/escalate`, { escalated_to_id: escalateTo, reason: escalateReason });
      setEscalateReason("");
      toast.success("Issue escalated");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleReopen = async () => {
    if (!reopenReason.trim()) return toast.error("Enter reason to reopen.");
    try {
      await api.post(`/tickets/${id}/reopen`, { reason: reopenReason });
      setReopenReason("");
      toast.success("Issue reopened");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleLinkTask = async () => {
    if (!linkTaskId) return;
    try {
      await api.post(`/tickets/${id}/link-task`, { task_id: linkTaskId });
      setLinkTaskId("");
      toast.success("Task linked");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleUpload = async (file?: File) => {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      await api.post(`/tickets/${id}/attachments`, form);
      toast.success("Attachment uploaded");
      refresh();
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handleDownload = async (attachmentId: string, filename: string) => {
    try {
      const res = await api.get(`/tickets/${id}/attachments/${attachmentId}/download`, {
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

  if (isLoading || !ticket) return <div className="p-8 text-sm text-muted-foreground">Loading issue...</div>;

  return (
    <div className="space-y-6">
      <div>
        <div className="text-xs font-mono text-muted-foreground">
          {ticket.ticket_code} &bull; {ticket.category?.name}
        </div>
        <h1 className="text-2xl font-bold tracking-tight mt-1">{ticket.title}</h1>
        <div className="flex flex-wrap gap-2 mt-2">
          <StatusBadge status={ticket.status} />
          <PriorityBadge priority={ticket.priority} />
          {ticket.is_escalated && (
            <span className="inline-flex items-center gap-1 rounded-full bg-red-100 text-red-700 px-2.5 py-0.5 text-xs font-semibold">
              <AlertTriangle className="h-3 w-3" /> Escalated
            </span>
          )}
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="rounded-xl border bg-card p-5">
            <h3 className="font-semibold text-sm mb-2">Issue Description</h3>
            <p className="text-sm text-muted-foreground whitespace-pre-wrap">{ticket.description}</p>
            {ticket.resolution_summary && (
              <div className="mt-4 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-900 p-3 text-sm">
                <div className="font-semibold text-emerald-700 dark:text-emerald-300 text-xs mb-1">
                  Resolution Details
                </div>
                {ticket.resolution_summary}
              </div>
            )}
          </div>

          <div className="rounded-xl border bg-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-sm flex items-center gap-1.5">
                <Paperclip className="h-4 w-4" /> Attachments ({ticket.attachments.length})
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
              {ticket.attachments.map((a) => (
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

          <div className="rounded-xl border bg-card p-5 space-y-4">
            <h3 className="font-semibold text-sm">Discussion &amp; Internal Notes</h3>
            <div className="space-y-3">
              {ticket.comments.map((c) => (
                <div
                  key={c.id}
                  className={`rounded-lg p-3 text-sm border ${
                    c.is_internal
                      ? "bg-amber-50/70 dark:bg-amber-950/30 border-amber-200 dark:border-amber-900"
                      : "bg-muted/50 border-transparent"
                  }`}
                >
                  <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
                    <span className="font-semibold text-foreground flex items-center gap-1">
                      {c.is_internal && <Lock className="h-3 w-3 text-amber-600" />}
                      {c.author_name} {c.is_internal ? "(Internal Note)" : ""}
                    </span>
                    <span>{formatDateTime(c.created_at)}</span>
                  </div>
                  <p className="whitespace-pre-wrap">{c.body}</p>
                </div>
              ))}
            </div>

            <form onSubmit={handleComment} className="space-y-2">
              <textarea
                rows={2}
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Write a comment or internal note..."
                className="w-full p-2.5 rounded-lg border bg-background text-sm"
              />
              <div className="flex items-center justify-between">
                {hasPermission("tickets:internal_notes") ? (
                  <label className="inline-flex items-center gap-2 text-xs cursor-pointer">
                    <input
                      type="checkbox"
                      checked={isInternal}
                      onChange={(e) => setIsInternal(e.target.checked)}
                    />
                    Internal note (hidden from freelancers)
                  </label>
                ) : <span />}
                <button className="h-8 px-3 rounded-lg bg-primary text-primary-foreground text-xs font-medium inline-flex items-center gap-1">
                  <Send className="h-3.5 w-3.5" /> Post
                </button>
              </div>
            </form>
          </div>
        </div>

        <div className="space-y-4">
          {hasPermission("tickets:resolve") && ticket.status !== "resolved" && (
            <div className="rounded-xl border bg-card p-4 space-y-2.5">
              <h3 className="font-semibold text-sm flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Resolve Issue
              </h3>
              <textarea
                rows={2}
                value={resolution}
                onChange={(e) => setResolution(e.target.value)}
                placeholder="Resolution summary..."
                className="w-full p-2 rounded-lg border bg-background text-xs"
              />
              <button onClick={handleResolve} className="w-full h-8 rounded-lg bg-emerald-600 text-white text-xs font-medium">
                Mark Resolved
              </button>
            </div>
          )}

          {hasPermission("tickets:reopen") && ticket.status === "resolved" && (
            <div className="rounded-xl border bg-card p-4 space-y-2.5">
              <h3 className="font-semibold text-sm flex items-center gap-1.5">
                <RotateCcw className="h-4 w-4 text-orange-600" /> Reopen Issue
              </h3>
              <input
                value={reopenReason}
                onChange={(e) => setReopenReason(e.target.value)}
                placeholder="Reason for reopening..."
                className="w-full h-8 px-2 rounded-lg border bg-background text-xs"
              />
              <button onClick={handleReopen} className="w-full h-8 rounded-lg bg-orange-600 text-white text-xs font-medium">
                Reopen Issue
              </button>
            </div>
          )}

          {hasPermission("tickets:escalate") && (
            <div className="rounded-xl border bg-card p-4 space-y-2.5">
              <h3 className="font-semibold text-sm flex items-center gap-1.5">
                <AlertTriangle className="h-4 w-4 text-red-600" /> Escalate
              </h3>
              <select
                value={escalateTo}
                onChange={(e) => setEscalateTo(e.target.value)}
                className="w-full h-8 px-2 rounded-lg border bg-background text-xs"
              >
                <option value="">Escalate to...</option>
                {(users || []).map((u) => (
                  <option key={u.id} value={u.id}>{u.full_name}</option>
                ))}
              </select>
              <input
                value={escalateReason}
                onChange={(e) => setEscalateReason(e.target.value)}
                placeholder="Escalation reason..."
                className="w-full h-8 px-2 rounded-lg border bg-background text-xs"
              />
              <button onClick={handleEscalate} className="w-full h-8 rounded-lg bg-red-600 text-white text-xs font-medium">
                Escalate Issue
              </button>
            </div>
          )}

          {hasPermission("tickets:link_task") && (
            <div className="rounded-xl border bg-card p-4 space-y-2.5">
              <h3 className="font-semibold text-sm">Linked Tasks</h3>
              {ticket.linked_tasks.map((lt) => (
                <Link key={lt.id} to={`/tasks/${lt.id}`} className="block text-xs p-2 rounded border hover:bg-muted">
                  <span className="font-mono text-muted-foreground">{lt.task_code}</span> — {lt.title}
                </Link>
              ))}
              <div className="flex gap-1.5">
                <select
                  value={linkTaskId}
                  onChange={(e) => setLinkTaskId(e.target.value)}
                  className="flex-1 h-8 px-2 rounded-lg border bg-background text-xs"
                >
                  <option value="">Link task...</option>
                  {((tasksData?.items || []) as TaskItem[]).map((t) => (
                    <option key={t.id} value={t.id}>{t.task_code}</option>
                  ))}
                </select>
                <button onClick={handleLinkTask} className="h-8 px-2.5 rounded-lg border text-xs font-medium">
                  Link
                </button>
              </div>
            </div>
          )}

          <div className="rounded-xl border bg-card p-4 space-y-2">
            <h3 className="font-semibold text-sm">History</h3>
            <div className="space-y-2 max-h-56 overflow-y-auto text-xs">
              {ticket.history.map((h) => (
                <div key={h.id} className="border-l-2 border-purple-400/50 pl-2.5">
                  <div className="font-medium">{h.actor_name} &bull; {humanize(h.action)}</div>
                  {h.details && <div className="text-muted-foreground">{h.details}</div>}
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
