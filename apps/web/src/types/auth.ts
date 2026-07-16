export type OrganizationRole = "owner" | "admin" | "member";

export interface AuthUser {
  id: string;
  auth_user_id: string | null;
  email: string;
  full_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuthOrganization {
  id: string;
  name: string;
  slug: string;
  role: OrganizationRole;
}

export interface AuthMeResponse {
  user: AuthUser;
  organizations: AuthOrganization[];
}
