import { redirect } from "next/navigation";

import { apiRequestWithAccessToken, createConversation, type ConversationRead } from "@/lib/api";
import { createClient } from "@/lib/supabase/server";
import type { AuthMeResponse } from "@/types/auth";

interface NewConversationPageProps {
  params: Promise<{
    organizationId: string;
  }>;
}

async function getAccessToken(): Promise<string> {
  const supabase = await createClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();
  if (!session?.access_token) {
    redirect("/sign-in");
  }
  return session.access_token;
}

export default async function NewConversationPage({ params }: NewConversationPageProps) {
  const { organizationId } = await params;
  const accessToken = await getAccessToken();
  const authData = await apiRequestWithAccessToken<AuthMeResponse>(
    "/api/v1/auth/me",
    accessToken,
    { cache: "no-store" },
  );
  if (!authData.organizations.some((organization) => organization.id === organizationId)) {
    redirect("/dashboard");
  }
  const conversation: ConversationRead = await createConversation(organizationId, accessToken);
  redirect(`/dashboard/organizations/${organizationId}/conversations/${conversation.id}`);
}
