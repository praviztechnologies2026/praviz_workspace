import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { api, extractErrorMessage } from "@/api/client";
import { useAuth } from "@/store/AuthContext";
import { humanize } from "@/lib/utils";

export function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [phone, setPhone] = useState(user?.phone || "");
  const [bio, setBio] = useState(user?.bio || "");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.patch("/auth/me", { full_name: fullName, phone, bio });
      await refreshUser();
      toast.success("Profile updated");
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  const handlePassword = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/auth/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      toast.success("Password updated. Please sign in again.");
    } catch (err) {
      toast.error(extractErrorMessage(err));
    }
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">User Profile</h1>
        <p className="text-sm text-muted-foreground">
          {user?.email} &bull; {user?.roles?.map((r) => humanize(r)).join(", ")}
        </p>
      </div>

      <form onSubmit={handleSave} className="rounded-xl border bg-card p-6 space-y-4">
        <h3 className="font-semibold text-sm">Personal Details</h3>
        <div>
          <label className="block text-sm font-medium mb-1">Full Name</label>
          <input value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full h-10 px-3 rounded-lg border bg-background text-sm" />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Phone</label>
          <input value={phone} onChange={(e) => setPhone(e.target.value)} className="w-full h-10 px-3 rounded-lg border bg-background text-sm" />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Bio</label>
          <textarea rows={3} value={bio} onChange={(e) => setBio(e.target.value)} className="w-full p-3 rounded-lg border bg-background text-sm" />
        </div>
        <button className="h-9 px-4 rounded-lg bg-primary text-primary-foreground text-sm font-medium">
          Save Changes
        </button>
      </form>

      <form onSubmit={handlePassword} className="rounded-xl border bg-card p-6 space-y-4">
        <h3 className="font-semibold text-sm">Change Password</h3>
        <input type="password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} placeholder="Current Password" className="w-full h-10 px-3 rounded-lg border bg-background text-sm" />
        <input type="password" required minLength={10} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} placeholder="New Password (10+ characters)" className="w-full h-10 px-3 rounded-lg border bg-background text-sm" />
        <button className="h-9 px-4 rounded-lg bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 text-sm font-medium">
          Update Password
        </button>
      </form>
    </div>
  );
}
