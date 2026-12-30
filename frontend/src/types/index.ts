export type PriorityLevel = "low" | "medium" | "high" | "critical";

export type TaskStatus =
  | "draft"
  | "assigned"
  | "accepted"
  | "in_progress"
  | "on_hold"
  | "under_review"
  | "revision_required"
  | "completed"
  | "closed"
  | "cancelled";

export type TicketStatus =
  | "open"
  | "triaged"
  | "assigned"
  | "in_progress"
  | "waiting"
  | "escalated"
  | "resolved"
  | "closed"
  | "reopened";

export interface User {
  id: string;
  employee_code?: string | null;
  email: string;
  full_name: string;
  phone?: string | null;
  designation?: string | null;
  operational_focus?: string | null;
  employment_type?: "founder" | "employee" | "freelancer";
  department_id?: string | null;
  department_name?: string | null;
  bio?: string | null;
  is_active: boolean;
  is_founder?: boolean;
  roles: string[];
  permissions?: string[];
  workload?: {
    open_tasks: number;
    overdue_tasks: number;
    completed_tasks: number;
  };
}

export interface Department {
  id: string;
  name: string;
  code: string;
  operational_owner_role?: string | null;
  description?: string | null;
  member_count?: number;
}

export interface Project {
  id: string;
  code: string;
  name: string;
  description?: string | null;
  status: string;
  is_default: boolean;
}

export interface Category {
  id: string;
  name: string;
  slug: string;
  color: string;
  owner_role?: string | null;
  default_owner_role?: string | null;
}

export interface Tag {
  id: string;
  name: string;
  color: string;
}

export interface UserRef {
  id: string;
  full_name: string;
  email: string;
  designation?: string | null;
  is_primary?: boolean;
}

export interface TaskItem {
  id: string;
  task_code: string;
  title: string;
  description?: string | null;
  project_id: string;
  project?: { id: string; name: string; code: string } | null;
  category_id?: string | null;
  category?: { id: string; name: string; color: string; owner_role?: string | null } | null;
  parent_task_id?: string | null;
  priority: PriorityLevel;
  status: TaskStatus;
  start_date?: string | null;
  due_date?: string | null;
  estimated_hours?: number | null;
  progress_percent: number;
  created_by_id: string;
  created_by?: UserRef | null;
  assignees: UserRef[];
  tags: Tag[];
  is_overdue: boolean;
  is_archived: boolean;
  review_notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskDetail extends TaskItem {
  subtasks: TaskItem[];
  checklists: {
    id: string;
    title: string;
    is_completed: boolean;
    sort_order: number;
  }[];
  comments: {
    id: string;
    author_id: string;
    author_name: string;
    body: string;
    created_at: string;
  }[];
  attachments: {
    id: string;
    original_filename: string;
    file_size_bytes: number;
    mime_type: string;
    uploaded_by_name: string;
    created_at: string;
  }[];
  history: {
    id: string;
    action: string;
    from_status?: string | null;
    to_status?: string | null;
    note?: string | null;
    changed_by_name: string;
    created_at: string;
  }[];
  time_logs: {
    id: string;
    user_name: string;
    minutes_spent: number;
    work_date: string;
    description?: string | null;
  }[];
  linked_tickets: {
    id: string;
    ticket_code: string;
    title: string;
    status: string;
  }[];
}

export interface TicketItem {
  id: string;
  ticket_code: string;
  title: string;
  description: string;
  category_id: string;
  category?: { id: string; name: string; color: string } | null;
  priority: PriorityLevel;
  status: TicketStatus;
  reporter_id: string;
  reporter?: UserRef | null;
  assignees: UserRef[];
  is_escalated: boolean;
  escalated_to?: UserRef | null;
  escalation_reason?: string | null;
  resolution_summary?: string | null;
  resolved_by?: UserRef | null;
  resolved_at?: string | null;
  reopen_count: number;
  due_date?: string | null;
  created_at: string;
  updated_at: string;
}

export interface TicketDetail extends TicketItem {
  comments: {
    id: string;
    author_name: string;
    body: string;
    is_internal: boolean;
    created_at: string;
  }[];
  attachments: {
    id: string;
    original_filename: string;
    file_size_bytes: number;
    uploaded_by_name: string;
    created_at: string;
  }[];
  history: {
    id: string;
    action: string;
    from_status?: string | null;
    to_status?: string | null;
    details?: string | null;
    actor_name: string;
    created_at: string;
  }[];
  linked_tasks: {
    id: string;
    task_code: string;
    title: string;
    status: string;
  }[];
}

export interface NotificationItem {
  id: string;
  type: string;
  title: string;
  message: string;
  entity_type?: string | null;
  entity_id?: string | null;
  action_url?: string | null;
  is_read: boolean;
  created_at: string;
}

export interface EmailLogItem {
  id: string;
  recipient_email: string;
  subject_tag: string;
  subject: string;
  status: string;
  retry_count: number;
  max_retries: number;
  error_message?: string | null;
  sent_at?: string | null;
  created_at: string;
}
