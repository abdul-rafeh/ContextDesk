"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { apiRequestWithAccessToken } from "@/lib/api";
import { createClient } from "@/lib/supabase/client";

function slugify(value: string) {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export function CreateOrganizationForm() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const normalizedSlug = slugify(slug || name);
    if (!name.trim() || !normalizedSlug) {
      setError("Organization name is required.");
      return;
    }

    setLoading(true);
    const supabase = createClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();

    if (!session?.access_token) {
      setLoading(false);
      setError("Your session expired. Please sign in again.");
      return;
    }

    try {
      await apiRequestWithAccessToken("/api/v1/organizations", session.access_token, {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), slug: normalizedSlug }),
      });
      setName("");
      setSlug("");
      router.refresh();
    } catch {
      setError("Could not create the organization.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4 rounded-md border bg-card p-5 shadow-sm">
      <div>
        <h2 className="text-lg font-bold">Create organization</h2>
        <p className="mt-1 text-sm text-muted-foreground">Add a tenant workspace for a company or team.</p>
      </div>
      <label className="grid gap-2 text-sm font-medium">
        Organization name
        <input
          className="h-10 rounded-md border bg-background px-3 outline-none focus:ring-2 focus:ring-ring"
          value={name}
          onChange={(event) => setName(event.target.value)}
          required
        />
      </label>
      <label className="grid gap-2 text-sm font-medium">
        Slug
        <input
          className="h-10 rounded-md border bg-background px-3 outline-none focus:ring-2 focus:ring-ring"
          value={slug}
          onChange={(event) => setSlug(event.target.value)}
          placeholder={slugify(name)}
        />
      </label>
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
      <Button type="submit" disabled={loading}>
        {loading ? "Creating..." : "Create organization"}
      </Button>
    </form>
  );
}
