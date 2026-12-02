import Link from "next/link";
import { ArrowRight, DatabaseZap, Layers3 } from "lucide-react";

import { Button } from "@/components/ui/button";

export function SiteNav() {
  return (
    <header className="sticky top-0 z-10 border-b bg-card/95 shadow-sm backdrop-blur">
      <nav className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 lg:px-8">
        <Link href="/" className="flex items-center gap-3 text-base font-bold text-foreground">
          <span className="flex h-9 w-9 items-center justify-center rounded-md bg-foreground text-background">
            <Layers3 aria-hidden="true" className="h-5 w-5" />
          </span>
          <span className="leading-none">ContextDesk</span>
          <span className="hidden rounded-sm border bg-secondary px-2 py-1 text-[11px] font-bold text-secondary-foreground md:inline-flex">
            RAG platform
          </span>
        </Link>
        <div className="flex items-center gap-2">
          <Button asChild size="sm" variant="ghost" className="hidden sm:inline-flex">
            <Link href="/#architecture">Platform</Link>
          </Button>
          <Button asChild size="sm" variant="ghost" className="hidden md:inline-flex">
            <Link href="/#operations">
              <DatabaseZap className="h-4 w-4" />
              Operations
            </Link>
          </Button>
          <Button asChild size="sm" variant="outline">
            <Link href="/sign-in">Sign in</Link>
          </Button>
          <Button asChild size="sm">
            <Link href="/dashboard">
              Dashboard
              <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
        </div>
      </nav>
    </header>
  );
}
