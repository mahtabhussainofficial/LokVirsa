"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const navItems = [
  { href: "/", label: "Home" },
  { href: "/learn", label: "Kids Zone" },
  { href: "/learn/alphabets", label: "Alphabets" },
  { href: "/learn/words", label: "Words" },
] as const;

export function SiteHeader() {
  const pathname = usePathname();

  return (
    <header className="border-b border-neutral-200 bg-white">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 sm:px-6">
        <Link
          href="/"
          className="inline-flex min-h-14 items-center gap-2.5 py-3 text-lg font-bold tracking-tight text-black focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
        >
          <span
            aria-hidden="true"
            className="inline-block h-4 w-4 rounded-xs border border-black bg-brand"
          />
          <span>LokVirsa</span>
        </Link>

        <nav aria-label="Main navigation" className="flex items-center gap-6">
          {navItems.map((item) => {
            const isActive =
              item.href === "/" || item.href === "/learn"
                ? pathname === item.href
                : pathname.startsWith(item.href);

            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "inline-flex min-h-14 items-center border-b-4 text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black",
                  isActive
                    ? "border-brand text-black"
                    : "border-transparent text-neutral-600 hover:border-neutral-300 hover:text-black",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
