"use client";

import { useCallback, useState, type FormEvent } from "react";

import { FEATURE_KEYS, fromMinor, LIMIT_KEYS, platformBilling, toMinor, type FeatureKey, type LimitKey, type Plan, type PlanInput } from "@/lib/billing";
import { tr } from "@/lib/i18n";

import { featureLabels, limitLabels, limitText, planName, priceText } from "../billing/labels";
import { Loading, Table, td, useLoad } from "../tenant/shared";
import { Badge, Button, Card, Field, Select } from "../ui";
import { Check, n, TextArea, useAct } from "./common";

type Form = {
  code: string;
  name: string;
  name_fa: string;
  description: string;
  description_fa: string;
  price: string;
  currency: string;
  interval: "month" | "year";
  trial_days: string;
  limits: Record<LimitKey, string>;
  features: FeatureKey[];
  public: boolean;
  active: boolean;
  contact_sales: boolean;
  sort_order: string;
};

const blankLimits = Object.fromEntries(LIMIT_KEYS.map((k) => [k, ""])) as Record<LimitKey, string>;
const empty: Form = {
  code: "",
  name: "",
  name_fa: "",
  description: "",
  description_fa: "",
  price: "0",
  currency: "IRR",
  interval: "month",
  trial_days: "0",
  limits: blankLimits,
  features: [],
  public: true,
  active: true,
  contact_sales: false,
  sort_order: "0",
};

function toForm(p: Plan): Form {
  return {
    code: p.code,
    name: p.name,
    name_fa: p.name_fa,
    description: p.description,
    description_fa: p.description_fa,
    price: fromMinor(p.price_minor, p.currency),
    currency: p.currency,
    interval: p.interval,
    trial_days: String(p.trial_days),
    limits: Object.fromEntries(LIMIT_KEYS.map((k) => [k, p.limits[k] === null || p.limits[k] === undefined ? "" : String(p.limits[k])])) as Record<LimitKey, string>,
    features: [...p.features],
    public: p.public,
    active: p.active,
    contact_sales: p.contact_sales,
    sort_order: String(p.sort_order),
  };
}

type Errors = Partial<Record<string, string>>;

/** The form as the API wants it, or the fields that are wrong. Blank limit = unlimited. */
export function planPayload(f: Form): { ok: true; body: PlanInput } | { ok: false; errors: Errors } {
  const errors: Errors = {};
  const currency = f.currency.trim().toUpperCase();
  if (!/^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$/.test(f.code.trim())) errors.code = tr("حروف کوچک لاتین، رقم و خط تیره (تا ۳۲ نویسه).", "Lowercase letters, digits and dashes (up to 32).");
  if (!f.name.trim()) errors.name = tr("نام انگلیسی لازم است.", "An English name is needed.");
  if (!f.name_fa.trim()) errors.name_fa = tr("نام فارسی لازم است.", "A Persian name is needed.");
  if (!/^[A-Z]{3}$/.test(currency)) errors.currency = tr("کد سه‌حرفی ارز، مثل IRR یا USD.", "A three-letter currency code, like IRR or USD.");
  const price = errors.currency ? NaN : toMinor(f.price, currency);
  if (!Number.isFinite(price)) errors.price = tr("مبلغ معتبر نیست.", "Not a valid amount.");
  const trial = Number(f.trial_days);
  if (!Number.isInteger(trial) || trial < 0 || trial > 365) errors.trial_days = tr("عددی از ۰ تا ۳۶۵.", "A number from 0 to 365.");
  const sort = Number(f.sort_order);
  if (!Number.isInteger(sort) || sort < 0) errors.sort_order = tr("عدد صحیح نامنفی.", "A whole number from 0.");
  const limits: Partial<Record<LimitKey, number | null>> = {};
  for (const k of LIMIT_KEYS) {
    const v = f.limits[k].trim();
    if (v === "") {
      limits[k] = null;
      continue;
    }
    const x = Number(v);
    if (!Number.isInteger(x) || x < 0) errors[`limit_${k}`] = tr("عدد صحیح نامنفی، یا خالی برای نامحدود.", "A whole number, or blank for unlimited.");
    else limits[k] = x;
  }
  if (Object.keys(errors).length) return { ok: false, errors };
  return {
    ok: true,
    body: {
      code: f.code.trim(),
      name: f.name.trim(),
      name_fa: f.name_fa.trim(),
      description: f.description.trim(),
      description_fa: f.description_fa.trim(),
      price_minor: price,
      currency,
      interval: f.interval,
      trial_days: trial,
      limits,
      features: f.features,
      public: f.public,
      active: f.active,
      contact_sales: f.contact_sales,
      sort_order: sort,
    },
  };
}

export function PlansAdmin({ canManage }: { canManage: boolean }) {
  const fetchPlans = useCallback(() => platformBilling.plans(), []);
  const [plans, reload] = useLoad<Plan[]>(fetchPlans);
  const [editing, setEditing] = useState<Plan | "new" | null>(null);
  const [form, setForm] = useState<Form>(empty);
  const [errors, setErrors] = useState<Errors>({});
  const { busy, act, notice } = useAct(reload);

  function open(p: Plan | "new") {
    setEditing(p);
    setForm(p === "new" ? empty : toForm(p));
    setErrors({});
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const r = planPayload(form);
    if (!r.ok) {
      setErrors(r.errors);
      return;
    }
    setErrors({});
    const ok = await act("save", async () => {
      if (editing === "new") {
        await platformBilling.createPlan(r.body);
        return tr("پلن ساخته شد.", "Plan created.");
      }
      const { code: _code, ...rest } = r.body;
      void _code;
      await platformBilling.updatePlan((editing as Plan).id, rest);
      return tr("پلن ذخیره شد. قیمت تازه از دوره بعد هر مشترک اعمال می‌شود.", "Plan saved. A new price applies from each subscriber's next period.");
    });
    if (ok) setEditing(null);
  }

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));

  return (
    <Card
      title={tr("پلن‌ها و قیمت‌ها", "Plans and prices")}
      actions={canManage ? <Button variant="ghost" onClick={() => open("new")}>{tr("پلن تازه", "New plan")}</Button> : null}
    >
      <div className="flex flex-col gap-4">
        {notice}
        <Loading state={plans} empty={(d) => d.length === 0}>
          {(list) => (
            <Table
              caption={tr("پلن‌ها", "Plans")}
              head={[tr("پلن", "Plan"), tr("قیمت", "Price"), tr("دانش‌آموز", "Students"), tr("وضعیت", "Status"), ""]}
            >
              {list.map((p) => (
                <tr key={p.id}>
                  <td className={td}>
                    <span className="font-medium">{planName(p)}</span> <span dir="ltr" className="text-xs text-text-muted">{p.code}</span>
                  </td>
                  <td className={td}>{priceText(p)}</td>
                  <td className={td}>{limitText(p.limits.students)}</td>
                  <td className={td}>
                    <span className="flex flex-wrap gap-1">
                      <Badge tone={p.active ? "success" : "neutral"}>{p.active ? tr("فعال", "Active") : tr("غیرفعال", "Inactive")}</Badge>
                      {p.public ? <Badge>{tr("عمومی", "Public")}</Badge> : <Badge>{tr("خصوصی", "Private")}</Badge>}
                      {p.trial_days ? <Badge>{tr(`${n(p.trial_days)} روز آزمایشی`, `${p.trial_days}-day trial`)}</Badge> : null}
                    </span>
                  </td>
                  <td className={td}>
                    {canManage ? (
                      <Button variant="ghost" onClick={() => open(p)}>
                        {tr("ویرایش", "Edit")}
                      </Button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>

        {editing ? (
          <form onSubmit={submit} noValidate className="flex flex-col gap-4 rounded-[var(--radius-md)] border border-border p-4" aria-label={tr("فرم پلن", "Plan form")}>
            <h3 className="font-bold">{editing === "new" ? tr("پلن تازه", "New plan") : tr("ویرایش پلن", "Edit plan")}</h3>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field id="plan-code" label={tr("کد", "Code")} dir="ltr" value={form.code} disabled={editing !== "new"} error={errors.code} onChange={(e) => set("code", e.target.value)} />
              <Field id="plan-sort" label={tr("ترتیب نمایش", "Display order")} inputMode="numeric" value={form.sort_order} error={errors.sort_order} onChange={(e) => set("sort_order", e.target.value)} />
              <Field id="plan-name-fa" label={tr("نام فارسی", "Persian name")} value={form.name_fa} error={errors.name_fa} onChange={(e) => set("name_fa", e.target.value)} />
              <Field id="plan-name" label={tr("نام انگلیسی", "English name")} dir="ltr" value={form.name} error={errors.name} onChange={(e) => set("name", e.target.value)} />
              <TextArea id="plan-desc-fa" label={tr("توضیح فارسی", "Persian description")} value={form.description_fa} onChange={(v) => set("description_fa", v)} />
              <TextArea id="plan-desc" label={tr("توضیح انگلیسی", "English description")} value={form.description} onChange={(v) => set("description", v)} />
              <Field id="plan-price" label={tr("قیمت هر دوره", "Price a period")} inputMode="decimal" dir="ltr" value={form.price} error={errors.price} onChange={(e) => set("price", e.target.value)} />
              <Field id="plan-currency" label={tr("ارز", "Currency")} dir="ltr" value={form.currency} error={errors.currency} onChange={(e) => set("currency", e.target.value)} />
              <Select id="plan-interval" label={tr("دوره", "Period")} value={form.interval} onChange={(e) => set("interval", e.target.value as Form["interval"])}>
                <option value="month">{tr("ماهانه", "Monthly")}</option>
                <option value="year">{tr("سالانه", "Yearly")}</option>
              </Select>
              <Field id="plan-trial" label={tr("روزهای آزمایشی", "Trial days")} inputMode="numeric" value={form.trial_days} error={errors.trial_days} onChange={(e) => set("trial_days", e.target.value)} />
            </div>
            <fieldset className="flex flex-col gap-2">
              <legend className="text-sm font-bold">{tr("سقف‌ها (خالی = نامحدود)", "Limits (blank = unlimited)")}</legend>
              <div className="grid gap-3 sm:grid-cols-3">
                {LIMIT_KEYS.map((k) => (
                  <Field
                    key={k}
                    id={`plan-limit-${k}`}
                    label={limitLabels[k] ?? k}
                    inputMode="numeric"
                    value={form.limits[k]}
                    error={errors[`limit_${k}`]}
                    onChange={(e) => set("limits", { ...form.limits, [k]: e.target.value })}
                  />
                ))}
              </div>
            </fieldset>
            <fieldset className="flex flex-col gap-1">
              <legend className="text-sm font-bold">{tr("امکانات", "Features")}</legend>
              <div className="grid sm:grid-cols-2">
                {FEATURE_KEYS.map((f) => (
                  <Check
                    key={f}
                    id={`plan-feature-${f}`}
                    label={featureLabels[f] ?? f}
                    checked={form.features.includes(f)}
                    onChange={(on) => set("features", on ? [...form.features, f] : form.features.filter((x) => x !== f))}
                  />
                ))}
              </div>
            </fieldset>
            <div className="flex flex-wrap gap-4">
              <Check id="plan-public" label={tr("در صفحه قیمت‌ها نمایش داده شود", "Shown on the pricing page")} checked={form.public} onChange={(v) => set("public", v)} />
              <Check id="plan-active" label={tr("برای اشتراک تازه فعال است", "Open to new subscriptions")} checked={form.active} onChange={(v) => set("active", v)} />
              <Check id="plan-contact" label={tr("فروش با تماس (بدون پرداخت آنلاین)", "Sold by contact (no online payment)")} checked={form.contact_sales} onChange={(v) => set("contact_sales", v)} />
            </div>
            <div className="flex gap-2">
              <Button type="submit" busy={busy === "save"}>
                {tr("ذخیره", "Save")}
              </Button>
              <Button type="button" variant="ghost" onClick={() => setEditing(null)}>
                {tr("انصراف", "Cancel")}
              </Button>
            </div>
          </form>
        ) : null}
      </div>
    </Card>
  );
}
