import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, extractErrorMessage } from "@/api/client";
import type { Category, Project, UserRef } from "@/types";

export function CreateTaskPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [projectId, setProjectId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [priority, setPriority] = useState("medium");
  const [startDate, setStartDate] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [estimatedHours, setEstimatedHours] = useState("");
  const [assigneeIds, setAssigneeIds] = useState<string[]>([]);
  const [checklistText, setChecklistText] = useState("");
  const [saving, setSaving] = useState(false);

  const { data: projects } = useQuery<Project[]>({
    queryKey: ["projects"],
    queryFn: async () => (await api.get("/projects")).data,
  });
  const { data: categories } = useQuery<Category[]>({
    queryKey: ["task-categories"],
    queryFn: async () => (await api.get("/task-categories")).data,
  });
  const { data: users } = useQuery<UserRef[]>({
    queryKey: ["users", "directory"],
    queryFn: async () => (await api.get("/users/directory")).data,
  });

  const toggleAssignee = (uid: string) => {
    setAssigneeIds((prev) =>
      prev.includes(uid) ? prev.filter((id) => id !== uid) : [...prev, uid]
    );
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const checklists = checklistText
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean);
      const res = await api.post("/tasks", {
        title,
        description: description || undefined,
        project_id: projectId || undefined,
        category_id: categoryId || undefined,
        priority,
        start_date: startDate || undefined,
        due_date: dueDate ? new Date(dueDate).toISOString() : undefined,
        estimated_hours: estimatedHours ? Number(estimatedHours) : undefined,
        assignee_ids: assigneeIds,
        checklists,
      });
      await qc.invalidateQueries({ queryKey: ["tasks"] });
      toast.success(`Created ${res.data.task_code}`);
      navigate(`/tasks/${res.data.id}`);
    } catch (err) {
      toast.error(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Create Task</h1>
        <p className="text-sm text-muted-foreground">
          A unique ID (PRV-TASK-YYYY-0001) will be generated automatically.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="rounded-xl border bg-card p-6 space-y-4 shadow-sm">
        <div>
          <label className="block text-sm font-medium mb-1">Task Title *</label>
          <input
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., Register PRAVIZ domain and configure DNS"
            className="w-full h-10 px-3 rounded-lg border bg-background text-sm"
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-1">Detailed Description</label>
          <textarea
            rows={4}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full p-3 rounded-lg border bg-background text-sm"
          />
        </div>

        <div className="grid sm:grid-cols-3 gap-4">
          <div>
            <label className="block text-sm font-medium mb-1">Project</label>
            <select
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              className="w-full h-10 px-2.5 rounded-lg border bg-background text-sm"
            >
              <option value="">Default Startup Project</option>
              {(projects || []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Category</label>
            <select
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              className="w-full h-10 px-2.5 rounded-lg border bg-background text-sm"
            >
              <option value="">Select category</option>
              {(categories || []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Priority</label>
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              className="w-full h-10 px-2.5 rounded-lg border bg-background text-sm"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </div>
        </div>

        <div className="grid sm:grid-cols-3 gap-4">
          <div>
            <label className="block text-sm font-medium mb-1">Start Date</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="w-full h-10 px-3 rounded-lg border bg-background text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Due Date</label>
            <input
              type="datetime-local"
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
              className="w-full h-10 px-3 rounded-lg border bg-background text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Estimated Hours</label>
            <input
              type="number"
              step="0.5"
              min="0"
              value={estimatedHours}
              onChange={(e) => setEstimatedHours(e.target.value)}
              className="w-full h-10 px-3 rounded-lg border bg-background text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">Assignees</label>
          <div className="flex flex-wrap gap-2">
            {(users || []).map((u) => {
              const selected = assigneeIds.includes(u.id);
              return (
                <button
                  type="button"
                  key={u.id}
                  onClick={() => toggleAssignee(u.id)}
                  className={`px-3 py-1.5 rounded-full text-xs font-medium border transition ${
                    selected
                      ? "bg-primary text-primary-foreground border-primary"
                      : "bg-background hover:bg-muted"
                  }`}
                >
                  {u.full_name}
                </button>
              );
            })}
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium mb-1">
            Initial Checklist Items <span className="text-muted-foreground font-normal">(one per line)</span>
          </label>
          <textarea
            rows={3}
            value={checklistText}
            onChange={(e) => setChecklistText(e.target.value)}
            placeholder="Draft document&#10;Founder review&#10;Submit final filing"
            className="w-full p-3 rounded-lg border bg-background text-sm"
          />
        </div>

        <div className="flex items-center justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="h-10 px-4 rounded-lg border text-sm font-medium hover:bg-muted"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="h-10 px-5 rounded-lg bg-primary text-primary-foreground text-sm font-semibold hover:opacity-90 disabled:opacity-60"
          >
            {saving ? "Creating..." : "Create Task"}
          </button>
        </div>
      </form>
    </div>
  );
}
