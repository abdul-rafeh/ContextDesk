import { notFound, redirect } from "next/navigation";

import { DocumentManager } from "@/components/dashboard/document-manager";
import { PageShell } from "@/components/dashboard/page-shell";
import { ApiError, apiRequestWithAccessToken, listDocuments } from "@/lib/api";
import { createClient } from "@/lib/supabase/server";
import type { AuthMeResponse } from "@/types/auth";

interface DocumentsPageProps {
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

export default async function OrganizationDocumentsPage({ params }: DocumentsPageProps) {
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

  const documents = await listDocuments(organizationId, accessToken);

  return (
    <PageShell width="wide">
      <DocumentManager
        organizationId={organization.id}
        organizationName={organization.name}
        role={organization.role}
        documents={documents}
      />
    </PageShell>
  );
}
