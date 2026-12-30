import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, extractErrorMessage } from "@/api/client";
import type { Category, UserRef } from "@/types";

export function CreateIssuePage() {
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [priority, setPriority] = useState("medium");
  const [assigneeIds, setAssigneeIds] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);

  const { data: categories } = useQuery<Category[]>({
    queryKey: ["ticket-categories"],
    queryFn: async () => (await api.get("/ticket-categories")).data,
  });
  const { data: users } = useQuery<UserRef[]>({
    queryKey: ["users", "directory"],
    queryFn: async () => (await api.get("/users/directory")).data,
  });

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!categoryId) {
      toast.error("Please select a category.");
      return;
    }
    setSaving(true);
    try {
      const res = await api.post("/tickets", {
        title,
        description,
        category_id: categoryId,
        priority,
        assignee_ids: assigneeIds,
      });
      await qc.invalidateQueries({ queryKey: ["tickets"] });
      toast.success(`Logged ${res.data.ticket_code}`);
      navigate(`/issues/${res.data.id}`);
    } catch (err) {
      toast.error(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Log New Issue</h1>
        <p className="text-sm text-muted-foreground">
          A unique ID (PRV-ISS-YYYY-0001) will be generated automatically.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="rounded-xl border bg-card p-6 space-y-4 shadow-sm">
        <div>
          <label className="block text-sm font-medium mb-1">Issue Title *</label>
          <input
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full h-10 px-3 rounded-lg border bg-background text-sm"
            placeholder="e.g., DNS SSL renewal warning on primary domain"
          />
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium mb-1">Category *</label>
            <select
              required
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              className="w-full h-10 px-2.5 rounded-lg border bg-background text-sm"
            >
              <option value="">Select category</option>
              {(categories || []).map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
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

        <div>
          <label className="block text-sm font-medium mb-1">Description *</label>
          <textarea
            required
            rows={5}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full p-3 rounded-lg border bg-background text-sm"
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">Assign To (optional)</label>
          <div className="flex flex-wrap gap-2">
            {(users || []).map((u) => {
              const selected = assigneeIds.includes(u.id);
              return (
                <button
                  type="button"
                  key={u.id}
                  onClick={() =>
                    setAssigneeIds((prev) =>
                      prev.includes(u.id) ? prev.filter((id) => id !== u.id) : [...prev, u.id]
                    )
                  }
                  className={`px-3 py-1.5 rounded-full text-xs font-medium border ${
                    selected ? "bg-primary text-primary-foreground border-primary" : "bg-background hover:bg-muted"
                  }`}
                >
                  {u.full_name}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={() => navigate(-1)} className="h-10 px-4 rounded-lg border text-sm">
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="h-10 px-5 rounded-lg bg-primary text-primary-foreground text-sm font-semibold disabled:opacity-60"
          >
            {saving ? "Submitting..." : "Submit Issue"}
          </button>
        </div>
      </form>
    </div>
  );
}
