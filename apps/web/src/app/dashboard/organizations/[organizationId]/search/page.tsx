import { notFound, redirect } from "next/navigation";

import { PageShell } from "@/components/dashboard/page-shell";
import { SemanticSearchPanel } from "@/components/dashboard/semantic-search-panel";
import { ApiError, apiRequestWithAccessToken } from "@/lib/api";
import { createClient } from "@/lib/supabase/server";
import type { AuthMeResponse } from "@/types/auth";

interface SearchPageProps {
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

export default async function OrganizationSearchPage({ params }: SearchPageProps) {
  const { organizationId } = await params;
  const accessToken = await getAccessToken();

  let authData: AuthMeResponse;
  try {
    authData = await apiRequestWithAccessToken<AuthMeResponse>(
      "/api/v1/auth/me",
      accessToken,
      { cache: "no-store" },
    );
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      redirect("/sign-in");
    }
    throw error;
  }

  const organization = authData.organizations.find((item) => item.id === organizationId);
  if (!organization) {
    notFound();
  }

  return (
    <PageShell>
      <SemanticSearchPanel organizationId={organization.id} organizationName={organization.name} />
    </PageShell>
  );
}
