import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Moon, Sun } from "lucide-react";
import { api } from "@/api/client";
import { useTheme } from "@/store/ThemeContext";

const PREF_LABELS: { key: string; label: string }[] = [
  { key: "in_app_enabled", label: "In-app notifications" },
  { key: "email_task_assigned", label: "Email when task is assigned or reassigned" },
  { key: "email_task_updated", label: "Email when task status changes" },
  { key: "email_task_completed", label: "Email when task is completed" },
  { key: "email_task_revision", label: "Email when revision is requested" },
  { key: "email_deadline_reminders", label: "Email for approaching/overdue reminders" },
  { key: "email_issue_events", label: "Email for issue creation, assignment & resolution" },
];

export function SettingsPage() {
  const { theme, toggleTheme } = useTheme();
  const qc = useQueryClient();

  const { data: prefs } = useQuery({
    queryKey: ["notifications", "preferences"],
    queryFn: async () => (await api.get("/notifications/preferences")).data,
  });

  const updatePref = async (key: string, value: boolean) => {
    await api.put("/notifications/preferences", { [key]: value });
    toast.success("Preferences saved");
    qc.invalidateQueries({ queryKey: ["notifications", "preferences"] });
  };

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-bold tracking-tight">Settings</h1>

      <div className="rounded-xl border bg-card p-6 flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-sm">Appearance</h3>
          <p className="text-xs text-muted-foreground">Switch between light and dark themes.</p>
        </div>
        <button
          onClick={toggleTheme}
          className="h-9 px-4 rounded-lg border text-sm font-medium inline-flex items-center gap-2 hover:bg-muted"
        >
          {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          {theme === "dark" ? "Light Mode" : "Dark Mode"}
        </button>
      </div>

      <div className="rounded-xl border bg-card p-6 space-y-4">
        <div>
          <h3 className="font-semibold text-sm">Notification Preferences</h3>
          <p className="text-xs text-muted-foreground">Control which alerts you receive by email and in-app.</p>
        </div>
        <div className="space-y-3">
          {PREF_LABELS.map(({ key, label }) => (
            <label key={key} className="flex items-center justify-between text-sm cursor-pointer">
              <span>{label}</span>
              <input
                type="checkbox"
                checked={Boolean(prefs?.[key])}
                onChange={(e) => updatePref(key, e.target.checked)}
                className="h-4 w-4 rounded border"
              />
            </label>
          ))}
        </div>
      </div>

      <div className="rounded-xl border bg-card p-6 text-xs text-muted-foreground space-y-1">
        <div className="font-semibold text-foreground text-sm">About PRAVIZ WORKSPACE</div>
        <div>PRAVIZ Technologies Pvt. Ltd. &bull; "Work Smart. Learn Better. Grow Together."</div>
        <div>Database: MongoDB &bull; Async Jobs: Redis + Celery &bull; Auth: Argon2id + JWT Rotation</div>
      </div>
    </div>
  );
}
