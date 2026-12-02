import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

interface PageShellProps {
  children: ReactNode;
  className?: string;
  width?: "default" | "wide";
}

export function PageShell({ children, className, width = "default" }: PageShellProps) {
  return (
    <main
      className={cn(
        "app-surface min-h-[calc(100vh-4rem)] px-5 py-8 lg:px-8",
        className,
      )}
    >
      <div className={cn("mx-auto", width === "wide" ? "max-w-7xl" : "max-w-5xl")}>
        {children}
      </div>
    </main>
  );
}

interface PageHeaderProps {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: ReactNode;
}

export function PageHeader({ eyebrow, title, description, actions }: PageHeaderProps) {
  return (
    <div className="surface-panel rounded-md border p-5 md:flex md:items-end md:justify-between md:gap-6">
      <div className="max-w-3xl">
        {eyebrow ? (
          <p className="text-xs font-bold uppercase text-primary">{eyebrow}</p>
        ) : null}
        <h1 className="mt-2 text-3xl font-bold text-foreground md:text-4xl">{title}</h1>
        {description ? (
          <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground md:text-base">
            {description}
          </p>
        ) : null}
      </div>
      {actions ? <div className="mt-5 flex flex-wrap items-center gap-2 md:mt-0">{actions}</div> : null}
    </div>
  );
}

interface MetricCardProps {
  label: string;
  value: string | number;
  detail?: string;
}

export function MetricCard({ label, value, detail }: MetricCardProps) {
  return (
    <div className="surface-panel rounded-md border p-4">
      <p className="text-xs font-semibold uppercase text-muted-foreground">{label}</p>
      <p className="mono-tabular mt-2 text-2xl font-bold">{value}</p>
      {detail ? <p className="mt-1 text-xs text-muted-foreground">{detail}</p> : null}
    </div>
  );
}

interface StatusPillProps {
  children: ReactNode;
  tone?: "neutral" | "success" | "warning" | "danger" | "info";
}

export function StatusPill({ children, tone = "neutral" }: StatusPillProps) {
  const toneClass = {
    neutral: "bg-muted text-muted-foreground",
    success: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    warning: "bg-amber-50 text-amber-800 ring-amber-200",
    danger: "bg-red-50 text-red-700 ring-red-200",
    info: "bg-sky-50 text-sky-700 ring-sky-200",
  }[tone];

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-sm px-2 py-1 text-xs font-bold capitalize ring-1 ring-inset",
        toneClass,
      )}
    >
      {children}
    </span>
  );
}
