"use client";

import { useCallback, useState, type ChangeEvent, type FormEvent } from "react";

import type { School } from "@/lib/api";
import { branding, brandStyle, contrast, isHexColor, MIN_CONTRAST, type Branding } from "@/lib/branding";
import { tr } from "@/lib/i18n";

import { Alert, Button, Card, Field, Select } from "../ui";
import { errorText, Loading, useLoad, type Notice } from "./shared";

/** The logo and name at the top of the workspace, in the brand's color when one is set. */
export function BrandHeader({
  brand,
  fallbackName,
  preview = false,
}: {
  brand: Branding | null;
  fallbackName: string;
  /** In the editor's preview: not a page heading, so the page keeps a single h1. */
  preview?: boolean;
}) {
  const name = brand?.display_name ?? fallbackName;
  const Name = preview ? "p" : "h1";
  return (
    <div className="flex items-center gap-3">
      {brand?.logo_url ? (
        // A raster logo served by the API with its own content hash in the URL.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={brand.logo_url} alt={preview ? "" : tr(`لوگوی ${name}`, `${name} logo`)} className="h-10 w-auto max-w-32 object-contain" />
      ) : null}
      <Name className="text-xl font-extrabold">{name}</Name>
    </div>
  );
}

/**
 * Name, color and logo of the organization or of one school. Organization owners and admins
 * edit the organization's; school admins and principals their school's. The API checks both.
 */
export function BrandingSection({
  tenantId,
  schools,
  tenantWide,
  onChanged,
}: {
  tenantId: string;
  schools: School[];
  tenantWide: boolean;
  onChanged: () => void;
}) {
  const [level, setLevel] = useState<string>(tenantWide ? "" : (schools[0]?.id ?? ""));
  const sid = level || null;
  return (
    <Card id="branding" title={tr("برند و ظاهر", "Branding")}>
      <div className="flex flex-col gap-4">
        <Select id="brand-level" label={tr("سطح برند", "Brand of")} value={level} onChange={(e) => setLevel(e.target.value)}>
          {tenantWide ? <option value="">{tr("کل سازمان", "The whole organization")}</option> : null}
          {schools.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        <BrandEditor key={level} tenantId={tenantId} schoolId={sid} onChanged={onChanged} />
      </div>
    </Card>
  );
}

function BrandEditor({ tenantId, schoolId, onChanged }: { tenantId: string; schoolId: string | null; onChanged: () => void }) {
  const fetchBrand = useCallback(() => branding.get(tenantId, schoolId), [tenantId, schoolId]);
  const [state, reload] = useLoad(fetchBrand);
  return <Loading state={state}>{(b) => <BrandForm brand={b} tenantId={tenantId} schoolId={schoolId} done={() => { void reload(); onChanged(); }} />}</Loading>;
}

function BrandForm({
  brand,
  tenantId,
  schoolId,
  done,
}: {
  brand: Branding;
  tenantId: string;
  schoolId: string | null;
  done: () => void;
}) {
  const [name, setName] = useState(brand.own.display_name ?? "");
  const [color, setColor] = useState(brand.own.primary_color ?? "");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);

  const colorOk = color === "" || (isHexColor(color) && contrast(color, "#ffffff") >= MIN_CONTRAST);
  const nameOk = name.trim() === "" || name.trim().length >= 2;
  const previewColor = color && isHexColor(color) ? color : brand.primary_color;

  async function run(work: () => Promise<unknown>, ok: string) {
    setBusy(true);
    setNotice(null);
    try {
      await work();
      setNotice({ tone: "success", text: ok });
      done();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  function save(e: FormEvent) {
    e.preventDefault();
    if (!colorOk || !nameOk) return;
    void run(
      () =>
        branding.update(tenantId, schoolId, {
          display_name: name.trim() || null,
          primary_color: color ? color.toLowerCase() : null,
        }),
      tr("برند ذخیره شد.", "Branding saved."),
    );
  }

  function upload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) void run(() => branding.setLogo(tenantId, schoolId, file), tr("لوگو بارگذاری شد.", "Logo uploaded."));
  }

  const inherited = schoolId
    ? tr("خالی بگذارید تا مقدار سازمان نمایش داده شود.", "Leave empty to show the organization's value.")
    : tr("خالی بگذارید تا نام و رنگ پیش‌فرض نمایش داده شود.", "Leave empty to show the default name and color.");

  return (
    <form onSubmit={save} className="flex flex-col gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          id="brand-name"
          label={tr("اسم روی سربرگ", "Name on the header")}
          value={name}
          maxLength={120}
          onChange={(e) => setName(e.target.value)}
          hint={inherited}
          error={nameOk ? undefined : tr("دست‌کم ۲ نویسه.", "At least 2 characters.")}
        />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="brand-color" className="text-sm font-medium">
            {tr("رنگ برند", "Brand color")}
          </label>
          <div className="flex items-center gap-2">
            <input
              id="brand-color-picker"
              type="color"
              aria-label={tr("انتخاب از پالت", "Pick from palette")}
              value={isHexColor(color) ? color : "#0f5f58"}
              onChange={(e) => setColor(e.target.value)}
              className="h-11 w-14 cursor-pointer rounded-[var(--radius-md)] border border-border bg-surface"
            />
            <input
              id="brand-color"
              dir="ltr"
              value={color}
              placeholder="#0f5f58"
              onChange={(e) => setColor(e.target.value.trim())}
              aria-invalid={colorOk ? undefined : true}
              aria-describedby="brand-color-help"
              className="min-h-11 w-full min-w-0 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-base text-text aria-[invalid=true]:border-danger"
            />
          </div>
          <p id="brand-color-help" className={`text-xs ${colorOk ? "text-text-muted" : "text-danger"}`}>
            {colorOk
              ? tr("رنگ‌های خیلی روشن پذیرفته نمی‌شوند تا متن خوانا بماند.", "Very light colors are refused so text stays readable.")
              : tr(
                  "این رنگ برای متن سفید روی آن خیلی روشن است؛ رنگ تیره‌تری انتخاب کنید.",
                  "Too light for white text on it; pick a darker color.",
                )}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy} disabled={!colorOk || !nameOk}>
          {tr("ثبت برند", "Save branding")}
        </Button>
      </div>

      <div className="flex flex-col gap-2">
        <label htmlFor="brand-logo" className="text-sm font-medium">
          {tr("پرونده لوگو", "Logo file")}
        </label>
        <input
          id="brand-logo"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          onChange={upload}
          disabled={busy}
          aria-describedby="brand-logo-help"
          className="text-sm"
        />
        <p id="brand-logo-help" className="text-xs text-text-muted">
          {tr("PNG، JPEG یا WebP. فایل SVG پذیرفته نمی‌شود.", "PNG, JPEG or WebP. SVG files are not accepted.")}
        </p>
        {brand.own.logo_url ? (
          <div>
            <Button type="button" variant="ghost" busy={busy} onClick={() => void run(() => branding.removeLogo(tenantId, schoolId), tr("لوگو برداشته شد.", "Logo removed."))}>
              {tr("برداشتن لوگو", "Remove logo")}
            </Button>
          </div>
        ) : null}
      </div>

      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}

      <div
        data-testid="brand-preview"
        className={`rounded-[var(--radius-md)] border border-border p-4 ${previewColor ? "branded" : ""}`}
        style={brandStyle(previewColor)}
      >
        <p className="mb-2 text-xs text-text-muted">{tr("پیش‌نمایش", "Preview")}</p>
        <BrandHeader brand={{ ...brand, display_name: name.trim() || brand.display_name }} fallbackName={brand.display_name} preview />
        <span className="mt-3 inline-flex min-h-11 items-center rounded-[var(--radius-md)] bg-primary px-4 text-sm font-semibold text-on-primary">
          {tr("دکمه نمونه", "Sample button")}
        </span>
      </div>
    </form>
  );
}
