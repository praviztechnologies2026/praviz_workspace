import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { CheckCheck, Mail, RefreshCw } from "lucide-react";
import { api, extractErrorMessage } from "@/api/client";
import { formatDateTime } from "@/lib/utils";
import { StatusBadge } from "@/components/shared/Badges";
import { useAuth } from "@/store/AuthContext";
import type { EmailLogItem, NotificationItem } from "@/types";

export function NotificationsPage() {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"inapp" | "email">("inapp");

  const { data } = useQuery({
    queryKey: ["notifications", "all"],
    queryFn: async () => (await api.get("/notifications?limit=100")).data,
  });

  const { data: emailLogs = [] } = useQuery<EmailLogItem[]>({
    queryKey: ["email-logs"],
    queryFn: async () => (await api.get("/email-logs?limit=100")).data,
    enabled: tab === "email" && hasPermission("email_logs:view"),
  });

  const items: NotificationItem[] = data?.items || [];

  const markAllRead = async () => {
    await api.post("/notifications/read-all");
    toast.success("All marked as read");
    qc.invalidateQueries({ queryKey: ["notifications"] });
  };

  const retryEmail = async (id: string) => {
    try {
      await api.post(`/email-logs/${id}/retry`);
      toast.success("Retry queued");
      qc.invalidateQueries({ queryKey: ["email-logs"] });
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold tracking-tight">Notifications</h1>
        {tab === "inapp" && (
          <button
            onClick={markAllRead}
            className="h-9 px-3 rounded-lg border text-xs font-medium inline-flex items-center gap-1.5 hover:bg-muted"
          >
            <CheckCheck className="h-4 w-4" /> Mark all read
          </button>
        )}
      </div>

      {hasPermission("email_logs:view") && (
        <div className="flex gap-2">
          <button
            onClick={() => setTab("inapp")}
            className={`h-9 px-4 rounded-lg text-sm font-medium border ${tab === "inapp" ? "bg-primary text-primary-foreground border-primary" : "bg-card"}`}
          >
            In-App Notifications
          </button>
          <button
            onClick={() => setTab("email")}
            className={`h-9 px-4 rounded-lg text-sm font-medium border inline-flex items-center gap-1.5 ${tab === "email" ? "bg-primary text-primary-foreground border-primary" : "bg-card"}`}
          >
            <Mail className="h-4 w-4" /> Email Delivery Logs
          </button>
        </div>
      )}

      {tab === "inapp" ? (
        <div className="rounded-xl border bg-card divide-y">
          {items.length === 0 && (
            <p className="p-8 text-center text-sm text-muted-foreground">No notifications yet.</p>
          )}
          {items.map((n) => (
            <div key={n.id} className={`p-4 flex items-start justify-between gap-4 ${n.is_read ? "opacity-75" : "bg-primary/5"}`}>
              <div>
                <div className="font-semibold text-sm">{n.title}</div>
                <p className="text-sm text-muted-foreground mt-0.5">{n.message}</p>
                <div className="text-[11px] text-muted-foreground mt-1">{formatDateTime(n.created_at)}</div>
              </div>
              {n.action_url && (
                <Link to={n.action_url} className="text-xs font-medium text-primary hover:underline shrink-0">
                  Open
                </Link>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="rounded-xl border bg-card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 border-b text-xs uppercase text-muted-foreground">
              <tr>
                <th className="text-left px-4 py-3">Subject</th>
                <th className="text-left px-4 py-3">Recipient</th>
                <th className="text-left px-4 py-3">Status</th>
                <th className="text-left px-4 py-3">Sent</th>
                <th className="text-right px-4 py-3">Retry</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {emailLogs.length === 0 && (
                <tr><td colSpan={5} className="p-8 text-center text-muted-foreground">No email logs yet.</td></tr>
              )}
              {emailLogs.map((log) => (
                <tr key={log.id}>
                  <td className="px-4 py-3">
                    <div className="font-medium text-xs">{log.subject}</div>
                    {log.error_message && <div className="text-[11px] text-red-600">{log.error_message}</div>}
                  </td>
                  <td className="px-4 py-3 text-xs">{log.recipient_email}</td>
                  <td className="px-4 py-3"><StatusBadge status={log.status} /></td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">{formatDateTime(log.sent_at || log.created_at)}</td>
                  <td className="px-4 py-3 text-right">
                    {log.status === "failed" && (
                      <button onClick={() => retryEmail(log.id)} className="text-xs px-2 py-1 rounded border inline-flex items-center gap-1 hover:bg-muted">
                        <RefreshCw className="h-3 w-3" /> Retry
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
