import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import type { Route } from "next";
import { MessageSquareText, Plus } from "lucide-react";

import { PageHeader, PageShell, StatusPill } from "@/components/dashboard/page-shell";
import { Button } from "@/components/ui/button";
import { apiRequestWithAccessToken, listConversations } from "@/lib/api";
import { createClient } from "@/lib/supabase/server";
import type { AuthMeResponse } from "@/types/auth";

interface ConversationsPageProps {
  params: Promise<{
    organizationId: string;
  }>;
}

async function getAccessToken(): Promise<string> {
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
  return session.access_token;
}

export default async function ConversationsPage({ params }: ConversationsPageProps) {
  const { organizationId } = await params;
  const accessToken = await getAccessToken();
  const authData = await apiRequestWithAccessToken<AuthMeResponse>(
    "/api/v1/auth/me",
    accessToken,
    { cache: "no-store" },
  );
  const organization = authData.organizations.find((item) => item.id === organizationId);
  if (!organization) {
    notFound();
  }
  const page = await listConversations(organizationId, accessToken);

  return (
    <PageShell width="wide">
      <PageHeader
        eyebrow={organization.name}
        title="Conversations"
        description="Persist grounded question-answer threads for this organization. Conversations are shared across organization members."
        actions={<NewConversationButton organizationId={organizationId} />}
      />
      <section className="surface-panel mt-6 overflow-hidden rounded-md border">
        {page.conversations.length ? (
          <div className="divide-y">
            {page.conversations.map((conversation) => (
              <Link
                key={conversation.id}
                href={
                  `/dashboard/organizations/${organizationId}/conversations/${conversation.id}` as Route
                }
                className="grid gap-4 p-5 transition-colors hover:bg-muted/35 md:grid-cols-[minmax(0,1fr)_120px_160px]"
              >
                <div className="flex min-w-0 gap-3">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
                    <MessageSquareText className="h-5 w-5" />
                  </span>
                  <div className="min-w-0">
                    <h2 className="truncate font-bold">{conversation.title}</h2>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {conversation.message_count} messages
                    </p>
                  </div>
                </div>
                <StatusPill tone={conversation.status === "active" ? "success" : "neutral"}>
                  {conversation.status}
                </StatusPill>
                <p className="text-sm text-muted-foreground">
                  {conversation.last_message_at
                    ? new Date(conversation.last_message_at).toLocaleString()
                    : "No messages yet"}
                </p>
              </Link>
            ))}
          </div>
        ) : (
          <div className="p-8 text-center">
            <MessageSquareText className="mx-auto h-9 w-9 text-muted-foreground" />
            <h2 className="mt-4 font-bold">No conversations yet</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Start a new conversation to ask persistent grounded follow-up questions.
            </p>
          </div>
        )}
      </section>
    </PageShell>
  );
}

function NewConversationButton({ organizationId }: { organizationId: string }) {
  return (
    <Button asChild>
      <Link href={`/dashboard/organizations/${organizationId}/conversations/new` as Route}>
        <Plus className="h-4 w-4" />
        New conversation
      </Link>
    </Button>
  );
}
