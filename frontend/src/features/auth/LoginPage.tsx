import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/store/AuthContext";
import { extractErrorMessage } from "@/api/client";

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await login(email, password);
      toast.success("Welcome back to PRAVIZ WORKSPACE");
      navigate("/");
    } catch (err) {
      toast.error(extractErrorMessage(err, "Invalid email or password."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex items-center justify-center p-4">
      <div className="w-full max-w-4xl grid md:grid-cols-2 rounded-2xl border bg-card shadow-xl overflow-hidden">
        <div className="hidden md:flex flex-col justify-between p-10 bg-slate-950 text-white">
          <div>
            <div className="inline-flex items-center gap-2.5">
              <div className="h-10 w-10 rounded-xl bg-blue-600 flex items-center justify-center font-bold">
                PW
              </div>
              <div>
                <div className="font-bold tracking-tight">PRAVIZ WORKSPACE</div>
                <div className="text-xs text-slate-400">PRAVIZ Technologies Pvt. Ltd.</div>
              </div>
            </div>
            <h1 className="mt-10 text-3xl font-bold leading-tight">
              Manage every launch task, issue, and team workflow in one place.
            </h1>
            <p className="mt-4 text-sm text-slate-400 leading-relaxed">
              Dedicated workspace for Co-Founders Syed Zaid Ali (CTO — Technical Operations) and
              Pranjal Joshi (COO — Business Operations).
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs text-sky-400 font-medium">
            <ShieldCheck className="h-4 w-4" />
            Work Smart. Learn Better. Grow Together.
          </div>
        </div>

        <div className="p-8 md:p-10 flex flex-col justify-center">
          <div className="md:hidden mb-6">
            <div className="font-bold text-lg">PRAVIZ WORKSPACE</div>
            <div className="text-xs text-muted-foreground">Work Smart. Learn Better. Grow Together.</div>
          </div>

          <h2 className="text-2xl font-bold tracking-tight">Sign in</h2>
          <p className="text-sm text-muted-foreground mt-1">
            Enter your company credentials to continue.
          </p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1.5">Email Address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@praviz.local"
                className="w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-1.5">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••"
                className="w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full h-10 rounded-lg bg-primary text-primary-foreground text-sm font-semibold hover:opacity-90 disabled:opacity-60 transition"
            >
              {submitting ? "Signing in..." : "Sign in to Workspace"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
