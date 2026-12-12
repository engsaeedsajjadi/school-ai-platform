// Every spec imports `test` from here. It fails a test when the browser reports a
// Content-Security-Policy violation on any page the test opened, also in the extra
// contexts a test makes for a second user, so a policy that blocks the app shows up here.
import { test as base, expect, type BrowserContext } from "@playwright/test";

export * from "@playwright/test";

function watch(context: BrowserContext, seen: string[]) {
  context.on("console", (message) => {
    if (message.type() === "error" && /Content Security Policy/i.test(message.text())) {
      // Drop query strings: a blocked LiveKit URL carries the participant's access token.
      seen.push(message.text().replace(/\?[^\s'"]*/g, "?…"));
    }
  });
}

export const test = base.extend<{ cspGuard: void }>({
  cspGuard: [
    async ({ context, browser }, provide) => {
      const seen: string[] = [];
      watch(context, seen);
      const newContext = browser.newContext.bind(browser);
      const newPage = browser.newPage.bind(browser);
      browser.newContext = async (options) => {
        const made = await newContext(options);
        watch(made, seen);
        return made;
      };
      browser.newPage = async (options) => {
        const page = await newPage(options);
        watch(page.context(), seen);
        return page;
      };
      try {
        await provide();
      } finally {
        browser.newContext = newContext;
        browser.newPage = newPage;
      }
      expect(seen, "Content-Security-Policy violations").toEqual([]);
    },
    { auto: true },
  ],
});
