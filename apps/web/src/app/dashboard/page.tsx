import Link from "next/link";
import { redirect } from "next/navigation";
import type { Route } from "next";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  DatabaseZap,
  FileText,
  MessagesSquare,
  MessageSquareText,
  Search,
  ShieldCheck,
} from "lucide-react";

import { CreateOrganizationForm } from "@/components/dashboard/create-organization-form";
import { MetricCard, PageHeader, PageShell, StatusPill } from "@/components/dashboard/page-shell";
import { Button } from "@/components/ui/button";
import { ApiError, apiRequestWithAccessToken } from "@/lib/api";
import { createClient } from "@/lib/supabase/server";
import type { AuthMeResponse } from "@/types/auth";

async function getDashboardData() {
  const supabase = await createClient();
  const { data: claims } = await supabase.auth.getClaims();

  if (!claims) {
    redirect("/sign-in");
  }

  const {
    data: { session },
  } = await supabase.auth.getSession();

  if (!session?.access_token) {
    redirect("/sign-in");
  }

  try {
    return await apiRequestWithAccessToken<AuthMeResponse>(
      "/api/v1/auth/me",
      session.access_token,
      { cache: "no-store" },
    );
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      redirect("/sign-in");
    }
    throw error;
  }
}

export default async function DashboardPage() {
  const data = await getDashboardData();
  const ownerCount = data.organizations.filter((organization) => organization.role === "owner").length;

  return (
    <PageShell width="wide">
      <PageHeader
        eyebrow="Dashboard"
        title={`Welcome, ${data.user.full_name ?? data.user.email}`}
        description="Manage tenant workspaces, upload knowledge sources, and move from retrieval evidence to grounded answers."
        actions={
          <form action="/sign-out" method="post">
            <Button type="submit" variant="outline">
              Sign out
            </Button>
          </form>
        }
      />

      <section className="mt-6 grid gap-4 md:grid-cols-3">
        <MetricCard label="Organizations" value={data.organizations.length} detail="Tenant workspaces" />
        <MetricCard label="Owned" value={ownerCount} detail="Full administrative control" />
        <MetricCard label="Identity" value="Verified" detail="Session synced" />
      </section>

      <section className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div>
          <div className="flex items-center justify-between gap-4">
            <div>
              <h2 className="text-xl font-bold">Organizations</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Choose a tenant workspace before accessing documents, retrieval, or answers.
              </p>
            </div>
          </div>

          {data.organizations.length ? (
            <div className="mt-4 grid gap-3 xl:grid-cols-2">
              {data.organizations.map((organization) => (
                <article key={organization.id} className="surface-panel rounded-md border p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex min-w-0 gap-3">
                      <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-md bg-foreground text-background">
                        <Building2 aria-hidden="true" className="h-6 w-6" />
                      </span>
                      <div className="min-w-0">
                        <h3 className="truncate text-base font-bold">{organization.name}</h3>
                        <p className="mt-1 truncate text-sm text-muted-foreground">
                          {organization.slug}
                        </p>
                      </div>
                    </div>
                    <StatusPill tone={organization.role === "owner" ? "success" : "neutral"}>
                      {organization.role}
                    </StatusPill>
                  </div>

                  <div className="mt-5 grid gap-3 border-y py-4 sm:grid-cols-3">
                    <div>
                      <p className="mono-tabular text-lg font-bold capitalize">{organization.role}</p>
                      <p className="text-xs font-semibold text-muted-foreground">Access role</p>
                    </div>
                    <div>
                      <p className="mono-tabular text-lg font-bold">Ready</p>
                      <p className="text-xs font-semibold text-muted-foreground">Tenant scope</p>
                    </div>
                    <div>
                      <p className="mono-tabular text-lg font-bold">RAG</p>
                      <p className="text-xs font-semibold text-muted-foreground">Enabled flow</p>
                    </div>
                  </div>

                  <div className="mt-5 grid gap-2 sm:grid-cols-2">
                    <Button asChild variant="outline" size="sm">
                      <Link
                        href={`/dashboard/organizations/${organization.id}/documents` as Route}
                      >
                        <FileText className="h-4 w-4" />
                        Documents
                      </Link>
                    </Button>
                    <Button asChild variant="outline" size="sm">
                      <Link href={`/dashboard/organizations/${organization.id}/ask` as Route}>
                        <MessageSquareText className="h-4 w-4" />
                        Ask
                      </Link>
                    </Button>
                    <Button asChild variant="outline" size="sm">
                      <Link
                        href={`/dashboard/organizations/${organization.id}/conversations` as Route}
                      >
                        <MessagesSquare className="h-4 w-4" />
                        Chat
                      </Link>
                    </Button>
                    <Button asChild variant="outline" size="sm">
                      <Link href={`/dashboard/organizations/${organization.id}/search` as Route}>
                        <Search className="h-4 w-4" />
                        Search
                      </Link>
                    </Button>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="surface-panel mt-4 rounded-md border p-8">
              <Building2 aria-hidden="true" className="h-8 w-8 text-muted-foreground" />
              <h3 className="mt-4 text-lg font-bold">No organizations yet</h3>
              <p className="mt-2 max-w-xl text-sm leading-6 text-muted-foreground">
                Create the first tenant workspace to start uploading documents and testing grounded
                answer workflows.
              </p>
            </div>
          )}
        </div>

        <aside className="space-y-4">
          <div className="surface-panel rounded-md border p-5">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-md bg-primary text-primary-foreground">
                <ShieldCheck aria-hidden="true" className="h-5 w-5" />
              </span>
              <div>
                <h2 className="font-bold">Tenant controls</h2>
                <p className="mt-1 text-sm text-muted-foreground">FastAPI enforces membership and roles.</p>
              </div>
            </div>
            <div className="mt-5 space-y-3 text-sm">
              {["JWT verified before sync", "Organization role checked on every tenant route", "Generated answers require validated citations"].map(
                (item) => (
                  <div key={item} className="flex items-center gap-2 text-muted-foreground">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-primary" />
                    {item}
                  </div>
                ),
              )}
            </div>
          </div>
          <div className="surface-panel rounded-md border p-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-bold">Operations snapshot</h2>
                <p className="mt-1 text-sm text-muted-foreground">Worker, retrieval, and answer path</p>
              </div>
              <DatabaseZap className="h-5 w-5 text-primary" />
            </div>
            <div className="mt-5 space-y-3">
              {["Document lifecycle", "Embedding rebuilds", "Grounded responses"].map((item) => (
                <div key={item} className="flex items-center justify-between rounded-md border bg-background px-3 py-2">
                  <span className="text-sm font-semibold">{item}</span>
                  <ArrowRight className="h-4 w-4 text-muted-foreground" />
                </div>
              ))}
            </div>
          </div>
          <CreateOrganizationForm />
        </aside>
      </section>
    </PageShell>
  );
}
