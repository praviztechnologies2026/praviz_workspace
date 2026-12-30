import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "@/store/AuthContext";
import { AppLayout } from "@/components/layout/AppLayout";
import { LoginPage } from "@/features/auth/LoginPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { TasksListPage } from "@/features/tasks/TasksListPage";
import { CreateTaskPage } from "@/features/tasks/CreateTaskPage";
import { TaskDetailsPage } from "@/features/tasks/TaskDetailsPage";
import { KanbanBoardPage } from "@/features/tasks/KanbanBoardPage";
import { CalendarPage } from "@/features/tasks/CalendarPage";
import { IssueDeskPage } from "@/features/tickets/IssueDeskPage";
import { CreateIssuePage } from "@/features/tickets/CreateIssuePage";
import { IssueDetailsPage } from "@/features/tickets/IssueDetailsPage";
import { TeamManagementPage } from "@/features/team/TeamManagementPage";
import { ProfilePage } from "@/features/team/ProfilePage";
import { NotificationsPage } from "@/features/notifications/NotificationsPage";
import { ReportsPage } from "@/features/reports/ReportsPage";
import { SettingsPage } from "@/features/settings/SettingsPage";

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background text-sm text-muted-foreground">
        Loading PRAVIZ WORKSPACE...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<DashboardPage />} />
        <Route path="/tasks/my" element={<TasksListPage scope="my" />} />
        <Route path="/tasks" element={<TasksListPage scope="all" />} />
        <Route path="/tasks/new" element={<CreateTaskPage />} />
        <Route path="/tasks/:id" element={<TaskDetailsPage />} />
        <Route path="/kanban" element={<KanbanBoardPage />} />
        <Route path="/calendar" element={<CalendarPage />} />
        <Route path="/issues" element={<IssueDeskPage />} />
        <Route path="/issues/new" element={<CreateIssuePage />} />
        <Route path="/issues/:id" element={<IssueDetailsPage />} />
        <Route path="/team" element={<TeamManagementPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
