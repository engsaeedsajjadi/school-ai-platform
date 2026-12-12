import { ServerAddressError, normalizeServer } from "@/src/config";
import { schoolWeekday, toLatinDigits, toPersianDigits, translator } from "@/src/i18n";
import { clientMsgId, parseSignal, rejoinDelay } from "@/src/live";
import { routeForLink } from "@/src/links";
import { audienceOf, teaches } from "@/src/roles";
import { formatRemaining } from "@/src/exam/AnswerInput";
import { secretKey } from "@/src/storage";

const TENANT = "3f1c8a52-1d2e-4b7a-9c3d-0a1b2c3d4e5f";

describe("server address", () => {
  it("keeps https and strips a trailing api prefix", () => {
    expect(normalizeServer(" https://school.example.ir/api/v1/ ")).toBe("https://school.example.ir");
    expect(normalizeServer("school.example.ir")).toBe("https://school.example.ir");
  });
  it("refuses plain http outside development, and anything with credentials or a query", () => {
    expect(() => normalizeServer("http://school.example.ir")).toThrow(ServerAddressError);
    expect(() => normalizeServer("https://user:pw@school.example.ir")).toThrow(ServerAddressError);
    expect(() => normalizeServer("https://school.example.ir/?next=evil")).toThrow(ServerAddressError);
    expect(() => normalizeServer("ftp://school.example.ir")).toThrow(ServerAddressError);
  });
  it("allows http only for this machine in development", () => {
    expect(normalizeServer("http://10.0.2.2:8000", true)).toBe("http://10.0.2.2:8000");
    expect(() => normalizeServer("http://192.168.1.5:8000", true)).toThrow(ServerAddressError);
  });
});

describe("Persian text", () => {
  it("converts digits both ways", () => {
    expect(toPersianDigits("12:05")).toBe("۱۲:۰۵");
    expect(toLatinDigits("۱۲۳٤")).toBe("1234");
  });
  it("picks the language and keeps English digits in English", () => {
    expect(translator("fa").t("سلام", "Hello")).toBe("سلام");
    expect(translator("en").t("سلام", "Hello")).toBe("Hello");
    expect(translator("en").num(42)).toBe("42");
    expect(translator("fa").num(42)).toBe("۴۲");
  });
  it("counts the school week from Saturday", () => {
    expect(schoolWeekday(new Date(2026, 11, 12))).toBe(0); // a Saturday
    expect(schoolWeekday(new Date(2026, 11, 18))).toBe(6); // a Friday
  });
});

describe("notification links", () => {
  it("opens the screen a link names and never leaves the app", () => {
    expect(routeForLink(`/t/${TENANT}#my-exams`)).toEqual({ route: "/exams", tenantId: TENANT });
    expect(routeForLink(`/t/${TENANT.toUpperCase()}#children`)).toEqual({ route: "/children", tenantId: TENANT });
    expect(routeForLink("https://evil.example/t/x#my-exams")).toEqual({ route: "/inbox", tenantId: null });
    expect(routeForLink(`/t/${TENANT}#unknown`).route).toBe("/inbox");
    expect(routeForLink(null).route).toBe("/inbox");
  });
});

describe("roles", () => {
  it("maps each membership role to the screens it sees", () => {
    expect(audienceOf("student")).toBe("student");
    expect(audienceOf("teacher")).toBe("teacher");
    expect(audienceOf("parent_guardian")).toBe("guardian");
    expect(audienceOf("school_admin")).toBe("staff");
    expect(teaches(audienceOf("guardian"))).toBe(false);
    expect(teaches(audienceOf("academic_deputy"))).toBe(true);
  });
});

describe("exam clock", () => {
  const latin = (s: string) => s;
  it("shows minutes and seconds, hours only when needed, never below zero", () => {
    expect(formatRemaining(65_000, latin)).toBe("01:05");
    expect(formatRemaining(3_725_000, latin)).toBe("1:02:05");
    expect(formatRemaining(-5, latin)).toBe("00:00");
    expect(formatRemaining(400, latin)).toBe("00:01");
  });
});

describe("live class signals", () => {
  const enc = (v: unknown) => new TextEncoder().encode(JSON.stringify(v));
  it("accepts only the API's own shape for this session", () => {
    expect(parseSignal(enc({ t: "chat", s: "abc" }), "abc")).toBe("chat");
    expect(parseSignal(enc({ t: "chat", s: "other" }), "abc")).toBeNull();
    expect(parseSignal(enc({ t: "run_code", s: "abc" }), "abc")).toBeNull();
    expect(parseSignal(new Uint8Array([1, 2, 3]), "abc")).toBeNull();
  });
  it("makes message ids the API accepts and backs off rejoins", () => {
    const id = clientMsgId((n) => Uint8Array.from({ length: n }, (_, i) => i * 37));
    expect(id).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
    expect([0, 1, 2, 10].map(rejoinDelay)).toEqual([1000, 2000, 4000, 30000]);
  });
});

describe("secure storage keys", () => {
  it("keeps one refresh slot per server, in characters the keychain accepts", () => {
    expect(secretKey("https://a.example.ir")).not.toBe(secretKey("https://b.example.ir"));
    expect(secretKey("https://a.example.ir:8443")).toMatch(/^[A-Za-z0-9._-]+$/);
  });
});
