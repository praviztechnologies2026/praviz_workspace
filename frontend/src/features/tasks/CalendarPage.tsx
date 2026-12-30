import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { api } from "@/api/client";
import type { TaskItem } from "@/types";

export function CalendarPage() {
  const [cursor, setCursor] = useState(() => new Date());
  const { data } = useQuery({
    queryKey: ["tasks", "calendar"],
    queryFn: async () => (await api.get("/tasks", { params: { scope: "all", page_size: 200 } })).data,
  });

  const tasks: TaskItem[] = data?.items || [];
  const year = cursor.getFullYear();
  const month = cursor.getMonth();
  const firstDay = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();

  const cells: (number | null)[] = [
    ...Array.from({ length: firstDay }, () => null),
    ...Array.from({ length: daysInMonth }, (_, i) => i + 1),
  ];

  const tasksForDay = (day: number) =>
    tasks.filter((t) => {
      if (!t.due_date) return false;
      const d = new Date(t.due_date);
      return d.getFullYear() === year && d.getMonth() === month && d.getDate() === day;
    });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold tracking-tight">Calendar</h1>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setCursor(new Date(year, month - 1, 1))}
            className="p-2 rounded-lg border hover:bg-muted"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="text-sm font-semibold w-36 text-center">
            {cursor.toLocaleString("en-IN", { month: "long", year: "numeric" })}
          </span>
          <button
            onClick={() => setCursor(new Date(year, month + 1, 1))}
            className="p-2 rounded-lg border hover:bg-muted"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="rounded-xl border bg-card overflow-hidden">
        <div className="grid grid-cols-7 bg-muted/50 border-b text-xs font-semibold text-center py-2">
          {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => (
            <div key={d}>{d}</div>
          ))}
        </div>
        <div className="grid grid-cols-7">
          {cells.map((day, idx) => (
            <div
              key={idx}
              className="min-h-24 border-b border-r p-1.5 text-xs bg-card last:border-r-0"
            >
              {day && (
                <>
                  <div className="font-semibold text-muted-foreground mb-1">{day}</div>
                  <div className="space-y-1">
                    {tasksForDay(day).map((t) => (
                      <Link
                        key={t.id}
                        to={`/tasks/${t.id}`}
                        className="block truncate rounded bg-primary/10 text-primary px-1.5 py-0.5 text-[11px] hover:bg-primary/20"
                        title={t.title}
                      >
                        {t.task_code}: {t.title}
                      </Link>
                    ))}
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
