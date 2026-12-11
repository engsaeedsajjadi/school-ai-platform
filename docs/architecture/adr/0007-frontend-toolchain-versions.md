# ADR-0007: نسخه TypeScript و ESLint

- Date: 2026-12-10 — Status: Accepted (بازبینی با هر انتشار eslint-config-next)

## Context
آخرین نسخه‌ها: TypeScript 7.0.2 و ESLint 10.16.0. ولی `eslint-config-next@16.5.1` نیازمند `typescript >=4.8.4 <6.1.0` است و pluginهای آن (`eslint-plugin-react`، `-import`، `-jsx-a11y`) ESLint 10 را در peerDependencies ندارند (نصب با ESLint 10 هشدار unmet peer داد).

## Decision
TypeScript 6.0.3 و ESLint 9.39.5 (آخرین 9.x) pin شدند. ESLint 9 پایان پشتیبانی است، اما فقط ابزار توسعه است و در bundle یا runtime نیست.

## Migration plan
با انتشار `eslint-config-next` سازگار با ESLint 10 / TS 7، هر دو ارتقا یابند و این ADR Superseded شود.
