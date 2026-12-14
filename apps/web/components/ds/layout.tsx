import type { ReactNode } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";

/** Page title block: breadcrumb, title, one line of description and the page's main actions. */
export function PageHeader({
  title,
  description,
  breadcrumb,
  actions,
  eyebrow,
}: {
  title: ReactNode;
  description?: ReactNode;
  breadcrumb?: BreadcrumbItem[];
  actions?: ReactNode;
  /** A short label above the title, like the school's name. */
  eyebrow?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {breadcrumb?.length ? <Breadcrumb items={breadcrumb} /> : null}
        {eyebrow ? <p className="text-caption font-semibold text-primary">{eyebrow}</p> : null}
        <h1 className="text-h1 text-text">{title}</h1>
        {description ? <p className="mt-1 max-w-3xl text-body text-text-muted">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export type BreadcrumbItem = {
  label: string;
  href?: string;
  /** Load the address as a full page (the workspace sets its own Permissions-Policy). */
  fullLoad?: boolean;
};

/** The trail to this page. The chevron points the reading way: left in Persian, right in English. */
export function Breadcrumb({ items, label = "مسیر صفحه" }: { items: BreadcrumbItem[]; label?: string }) {
  return (
    <nav aria-label={label} className="mb-1">
      <ol className="flex flex-wrap items-center gap-1 text-caption text-text-muted">
        {items.map((item, i) => {
          const last = i === items.length - 1;
          return (
            <li key={`${item.label}-${i}`} className="flex items-center gap-1">
              {item.href && !last ? (
                item.fullLoad ? (
                  <a href={item.href} className="rounded-sm hover:text-text hover:underline">
                    {item.label}
                  </a>
                ) : (
                  <Link href={item.href} className="rounded-sm hover:text-text hover:underline">
                    {item.label}
                  </Link>
                )
              ) : (
                <span aria-current={last ? "page" : undefined} className={last ? "font-medium text-text" : undefined}>
                  {item.label}
                </span>
              )}
              {!last ? (
                <>
                  <ChevronLeft aria-hidden="true" className="size-3.5 rtl:block ltr:hidden" />
                  <ChevronRight aria-hidden="true" className="size-3.5 rtl:hidden ltr:block" />
                </>
              ) : null}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/** A responsive grid for cards: one column on a phone, more as the screen widens. */
export function Grid({ children, cols = 3 }: { children: ReactNode; cols?: 2 | 3 | 4 }) {
  const c = cols === 4 ? "sm:grid-cols-2 xl:grid-cols-4" : cols === 3 ? "sm:grid-cols-2 xl:grid-cols-3" : "md:grid-cols-2";
  return <div className={`grid grid-cols-1 gap-4 ${c}`}>{children}</div>;
}

/** A row of filters and a search box above a list or table; wraps on small screens. */
export function FilterBar({ children, label }: { children: ReactNode; label: string }) {
  return (
    <div
      role="group"
      aria-label={label}
      className="flex flex-wrap items-end gap-3 rounded-[var(--radius-md)] border border-border bg-surface-muted/60 p-3"
    >
      {children}
    </div>
  );
}
