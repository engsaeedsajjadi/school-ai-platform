"use client";

import { useEffect, useState } from "react";

import { api, type Member } from "@/lib/api";
import { toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";

import { Field, Select } from "../ui";

const LIMIT = 50;

/**
 * Pick one active member of a role (optionally of one school). The list comes from the API
 * filtered by role and search text, so it works for schools with thousands of people.
 * `version` changes whenever members were added or changed elsewhere, to refetch.
 */
export function PersonPicker({
  id,
  label,
  tenantId,
  role,
  schoolId,
  value,
  onChange,
  version = 0,
}: {
  id: string;
  label: string;
  tenantId: string;
  role: string;
  schoolId?: string;
  value: string;
  onChange: (userId: string) => void;
  version?: number;
}) {
  const [q, setQ] = useState("");
  const [result, setResult] = useState<{ people: Member[]; total: number } | null>(null);

  useEffect(() => {
    let live = true;
    const timer = setTimeout(() => {
      api.listMembers(tenantId, LIMIT, 0, { role, schoolId, q }).then(
        (page) => {
          if (!live) return;
          const active = page.items.filter((m) => m.status === "active");
          const unique = [...new Map(active.map((m) => [m.user_id, m])).values()];
          setResult({ people: unique, total: page.total });
        },
        () => live && setResult({ people: [], total: 0 }),
      );
    }, q ? 300 : 0);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [tenantId, role, schoolId, q, version]);

  const more = result !== null && result.total > LIMIT;
  return (
    <div className="flex flex-col gap-2">
      <Field
        id={`${id}-search`}
        label={tr(`جست‌وجوی ${label}`, `Search ${label}`)}
        value={q}
        onChange={(e) => setQ(e.target.value)}
        hint={
          more
            ? tr(
                `${toPersianDigits(LIMIT)} نتیجه اول نمایش داده می‌شود؛ برای یافتن بقیه نام یا ایمیل را جست‌وجو کنید.`,
                `Showing the first ${LIMIT} results; search by name or email to find others.`,
              )
            : undefined
        }
      />
      <Select id={id} label={label} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{result === null ? tr("در حال بارگذاری…", "Loading…") : tr("انتخاب کنید", "Choose")}</option>
        {(result?.people ?? []).map((m) => (
          <option key={m.user_id} value={m.user_id}>
            {m.display_name} ({m.email})
          </option>
        ))}
      </Select>
    </div>
  );
}
