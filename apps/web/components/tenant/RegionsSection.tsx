"use client";

import { useCallback, useState, type FormEvent } from "react";

import { academics, type MyClass, type Region, type RegionInput, type RegionKind, type School } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { regionKindLabels, regionParentKind } from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { useSubmit } from "./AcademicsSection";
import { validateRegion, type Errors } from "./forms";
import { Loading, Table, td, useLoad, type Load } from "./shared";

/** Province > region > district, and which school sits in which region. */
export function RegionsSection({
  tenantId,
  regions,
  reloadRegions,
  schools,
  reloadSchools,
  canManage,
}: {
  tenantId: string;
  regions: Load<Region[]>;
  reloadRegions: () => Promise<void>;
  schools: School[];
  reloadSchools: () => Promise<void>;
  canManage: boolean;
}) {
  const empty: RegionInput = { kind: "province", name: "", code: "", parent_id: null };
  const [form, setForm] = useState<RegionInput>(empty);
  const [errors, setErrors] = useState<Errors<RegionInput>>({});
  const { busy, notice, run } = useSubmit();
  const list = regions.kind === "ok" ? regions.data : [];
  const byId = new Map(list.map((r) => [r.id, r]));
  const parents = list.filter((r) => r.kind === regionParentKind[form.kind]);
  const path = (r: Region): string => {
    const parent = r.parent_id ? byId.get(r.parent_id) : undefined;
    return parent ? `${path(parent)} › ${r.name}` : r.name;
  };

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const input = { ...form, parent_id: form.parent_id || null };
    const v = validateRegion(input);
    setErrors(v);
    if (Object.keys(v).length) return;
    const ok = await run(async () => {
      const r = await academics.createRegion(tenantId, input);
      return tr(`${regionKindLabels[r.kind]} «${r.name}» ثبت شد.`, `${regionKindLabels[r.kind]} "${r.name}" was added.`);
    });
    if (ok) {
      setForm({ ...empty, kind: form.kind, parent_id: form.parent_id });
      await reloadRegions();
    }
  }

  async function move(school: School, regionId: string) {
    const ok = await run(async () => {
      await academics.setSchoolRegion(tenantId, school.id, regionId || null);
      return tr(`منطقه «${school.name}» به‌روز شد.`, `Region of "${school.name}" updated.`);
    });
    if (ok) await reloadSchools();
  }

  return (
    <Card title={tr("مناطق", "Regions")}>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={regions} empty={(d) => d.length === 0}>
        {(rows) => (
          <Table caption={tr("مناطق", "Regions")} head={[tr("نوع", "Type"), tr("نام", "Name"), tr("شناسه", "Identifier")]}>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className={td}>
                  <Badge>{regionKindLabels[r.kind]}</Badge>
                </td>
                <td className={td}>{path(r)}</td>
                <td className={td} dir="ltr">
                  {r.code}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {canManage && schools.length && list.length ? (
        <div className="mt-5">
          <Table caption={tr("منطقه هر مدرسه", "Region of each school")} head={[tr("مدرسه", "School"), tr("منطقه", "Region")]}>
            {schools.map((s) => (
              <tr key={s.id}>
                <td className={td}>{s.name}</td>
                <td className={td}>
                  <select
                    aria-label={tr(`منطقه ${s.name}`, `Region of ${s.name}`)}
                    className="min-h-11 max-w-full min-w-0 rounded-[var(--radius-md)] border border-border bg-surface px-2 text-sm"
                    value={s.region_id ?? ""}
                    disabled={busy}
                    onChange={(e) => void move(s, e.target.value)}
                  >
                    <option value="">{tr("بدون منطقه", "No region")}</option>
                    {list.map((r) => (
                      <option key={r.id} value={r.id}>
                        {path(r)}
                      </option>
                    ))}
                  </select>
                </td>
              </tr>
            ))}
          </Table>
        </div>
      ) : null}
      {canManage ? (
        <form onSubmit={submit} noValidate aria-label={tr("افزودن منطقه", "Add region")} className="mt-5 grid gap-4 sm:grid-cols-4">
          <Select
            id="region-kind"
            label={tr("نوع", "Type")}
            value={form.kind}
            onChange={(e) => setForm({ ...form, kind: e.target.value as RegionKind, parent_id: null })}
          >
            {(["province", "region", "district"] as const).map((k) => (
              <option key={k} value={k}>
                {regionKindLabels[k]}
              </option>
            ))}
          </Select>
          <Field id="region-name" label={tr("نام", "Name")} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} error={errors.name} />
          <Field id="region-code" label={tr("شناسه (لاتین)", "Identifier (Latin)")} dir="ltr" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} error={errors.code} />
          <Select
            id="region-parent"
            label={tr("زیرمجموعه", "Under")}
            value={form.parent_id ?? ""}
            disabled={!regionParentKind[form.kind]}
            onChange={(e) => setForm({ ...form, parent_id: e.target.value || null })}
            error={errors.parent_id}
          >
            <option value="">{regionParentKind[form.kind] ? tr("انتخاب کنید", "Choose") : "—"}</option>
            {parents.map((r) => (
              <option key={r.id} value={r.id}>
                {path(r)}
              </option>
            ))}
          </Select>
          <div className="sm:col-span-4">
            <Button type="submit" busy={busy}>
              {tr("افزودن منطقه", "Add region")}
            </Button>
          </div>
        </form>
      ) : null}
    </Card>
  );
}

/** Classes the signed-in person teaches or attends (relationship-based on the server). */
export function MyClassesSection({ tenantId, schools }: { tenantId: string; schools: School[] }) {
  const [classes] = useLoad<MyClass[]>(useCallback(() => academics.myClasses(tenantId), [tenantId]));
  const schoolName = (id: string) => schools.find((s) => s.id === id)?.name ?? "—";
  if (classes.kind === "ok" && classes.data.length === 0) return null;
  return (
    <Card title={tr("کلاس‌های من", "My classes")}>
      <Loading state={classes}>
        {(rows) => (
          <Table caption={tr("کلاس‌های من", "My classes")} head={[tr("کلاس", "Class"), tr("درس", "Subject"), tr("مدرسه", "School"), tr("سال تحصیلی", "Academic year"), tr("نقش", "Role")]}>
            {rows.map((c) => (
              <tr key={`${c.classroom_id}-${c.subject_id ?? "student"}`}>
                <td className={td}>{c.classroom_name}</td>
                <td className={td}>{c.subject_name ?? "—"}</td>
                <td className={td}>{schoolName(c.school_id)}</td>
                <td className={td}>{c.academic_year_name}</td>
                <td className={td}>{c.role === "teacher" ? tr("معلم", "Teacher") : tr("دانش‌آموز", "Student")}</td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </Card>
  );
}
