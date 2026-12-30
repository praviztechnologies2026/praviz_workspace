import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { UserPlus } from "lucide-react";
import { api, extractErrorMessage } from "@/api/client";
import { useAuth } from "@/store/AuthContext";
import { humanize } from "@/lib/utils";
import type { Department, User } from "@/types";

export function TeamManagementPage() {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();
  const [showAdd, setShowAdd] = useState(false);

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [designation, setDesignation] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [roleCode, setRoleCode] = useState("employee");
  const [empType, setEmpType] = useState("employee");

  const { data: users = [], isLoading } = useQuery<User[]>({
    queryKey: ["users", "list"],
    queryFn: async () => (await api.get("/users")).data,
  });
  const { data: departments = [] } = useQuery<Department[]>({
    queryKey: ["departments"],
    queryFn: async () => (await api.get("/departments")).data,
  });

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/users", {
        full_name: fullName,
        email,
        password,
        designation: designation || undefined,
        department_id: departmentId || undefined,
        employment_type: empType,
        role_codes: [roleCode],
      });
      toast.success("Team member added");
      setShowAdd(false);
      setFullName("");
      setEmail("");
      setPassword("");
      qc.invalidateQueries({ queryKey: ["users"] });
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const toggleActive = async (u: User) => {
    try {
      await api.post(`/users/${u.id}/${u.is_active ? "deactivate" : "activate"}`);
      toast.success(`${u.full_name} ${u.is_active ? "deactivated" : "activated"}`);
      qc.invalidateQueries({ queryKey: ["users"] });
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Team Management</h1>
          <p className="text-sm text-muted-foreground">Founders, employees, freelancers, roles &amp; workload.</p>
        </div>
        {hasPermission("users:manage") && (
          <button
            onClick={() => setShowAdd((v) => !v)}
            className="h-9 px-4 rounded-lg bg-primary text-primary-foreground text-sm font-medium inline-flex items-center gap-1.5"
          >
            <UserPlus className="h-4 w-4" /> Add Member
          </button>
        )}
      </div>

      {showAdd && (
        <form onSubmit={handleCreate} className="rounded-xl border bg-card p-5 grid sm:grid-cols-3 gap-3 shadow-sm">
          <input required placeholder="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} className="h-9 px-3 rounded-lg border bg-background text-sm" />
          <input required type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} className="h-9 px-3 rounded-lg border bg-background text-sm" />
          <input required minLength={10} type="password" placeholder="Temp Password (10+ chars)" value={password} onChange={(e) => setPassword(e.target.value)} className="h-9 px-3 rounded-lg border bg-background text-sm" />
          <input placeholder="Designation" value={designation} onChange={(e) => setDesignation(e.target.value)} className="h-9 px-3 rounded-lg border bg-background text-sm" />
          <select value={departmentId} onChange={(e) => setDepartmentId(e.target.value)} className="h-9 px-2.5 rounded-lg border bg-background text-sm">
            <option value="">Select Department</option>
            {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <div className="flex gap-2">
            <select value={roleCode} onChange={(e) => setRoleCode(e.target.value)} className="flex-1 h-9 px-2 rounded-lg border bg-background text-sm">
              <option value="employee">Employee</option>
              <option value="freelancer">Freelancer</option>
              <option value="project_manager">Project Manager</option>
              <option value="cto">CTO</option>
              <option value="coo">COO</option>
              <option value="super_admin">Super Admin</option>
            </select>
            <select value={empType} onChange={(e) => setEmpType(e.target.value)} className="w-28 h-9 px-2 rounded-lg border bg-background text-sm">
              <option value="employee">Employee</option>
              <option value="freelancer">Freelancer</option>
              <option value="founder">Founder</option>
            </select>
          </div>
          <div className="sm:col-span-3 flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="h-9 px-3 rounded-lg border text-sm">Cancel</button>
            <button type="submit" className="h-9 px-4 rounded-lg bg-primary text-primary-foreground text-sm font-medium">Create User</button>
          </div>
        </form>
      )}

      <div className="rounded-xl border bg-card overflow-x-auto shadow-sm">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 border-b text-xs uppercase tracking-wider text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Member</th>
              <th className="text-left px-4 py-3">Department</th>
              <th className="text-left px-4 py-3">Role</th>
              <th className="text-left px-4 py-3">Workload</th>
              <th className="text-left px-4 py-3">Status</th>
              {hasPermission("users:manage") && <th className="text-right px-4 py-3">Action</th>}
            </tr>
          </thead>
          <tbody className="divide-y">
            {isLoading && <tr><td colSpan={6} className="px-4 py-8 text-center text-muted-foreground">Loading team...</td></tr>}
            {users.map((u) => (
              <tr key={u.id}>
                <td className="px-4 py-3">
                  <div className="font-medium">{u.full_name}</div>
                  <div className="text-xs text-muted-foreground">{u.designation || u.email}</div>
                </td>
                <td className="px-4 py-3 text-xs">{u.department_name || "—"}</td>
                <td className="px-4 py-3 text-xs">
                  {u.roles.map((r) => humanize(r)).join(", ")}
                </td>
                <td className="px-4 py-3 text-xs">
                  <span className="font-medium">{u.workload?.open_tasks ?? 0}</span> open &bull;{" "}
                  <span className="text-red-600">{u.workload?.overdue_tasks ?? 0}</span> overdue &bull;{" "}
                  <span className="text-emerald-600">{u.workload?.completed_tasks ?? 0}</span> done
                </td>
                <td className="px-4 py-3">
                  <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${u.is_active ? "bg-emerald-100 text-emerald-700" : "bg-slate-200 text-slate-600"}`}>
                    {u.is_active ? "Active" : "Inactive"}
                  </span>
                </td>
                {hasPermission("users:manage") && (
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => toggleActive(u)}
                      className="text-xs px-2.5 py-1 rounded border hover:bg-muted"
                    >
                      {u.is_active ? "Deactivate" : "Activate"}
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
