import { notFound, redirect } from "next/navigation";

import { ConversationChat } from "@/components/dashboard/conversation-chat";
import { PageShell } from "@/components/dashboard/page-shell";
import {
  ApiError,
  apiRequestWithAccessToken,
  listConversationMessages,
  type ConversationRead,
} from "@/lib/api";
import { createClient } from "@/lib/supabase/server";
import type { AuthMeResponse } from "@/types/auth";

interface ConversationPageProps {
  params: Promise<{
    organizationId: string;
    conversationId: string;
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

export default async function ConversationPage({ params }: ConversationPageProps) {
  const { organizationId, conversationId } = await params;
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

  let conversation: ConversationRead;
  try {
    conversation = await apiRequestWithAccessToken<ConversationRead>(
      `/api/v1/organizations/${organizationId}/conversations/${conversationId}`,
      accessToken,
      { cache: "no-store" },
    );
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      notFound();
    }
    throw error;
  }

  const messages = await listConversationMessages(organizationId, conversationId, accessToken);

  return (
    <PageShell width="wide">
      <ConversationChat
        organizationId={organizationId}
        organizationName={organization.name}
        conversation={conversation}
        initialMessages={messages.messages}
      />
    </PageShell>
  );
}
