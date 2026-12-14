import { test, expect } from "@playwright/test";

test.describe("Keyboard and motion preferences", () => {
  test("the skip link is the first tab stop and moves focus to main", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /make imagination/i })).toBeVisible();
    await expect(page.locator("a.skip-link").first()).toBeAttached();
    const skip = page.locator("a.skip-link").first();
    await expect
      .poll(async () => {
        await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
        await page.keyboard.press("Tab");
        return skip.evaluate((node) => node === document.activeElement);
      }, { timeout: 15000 })
      .toBe(true);
    await expect(skip).toHaveText("Skip to content");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/#main$/);
    await expect
      .poll(() => page.evaluate(() => document.activeElement?.id ?? ""))
      .toBe("main");
  });

  test("reduce-motion preference applies and survives a reload", async ({ page }) => {
    await page.goto("/platform/settings");
    const motion = page.getByRole("checkbox", { name: /Reduce interface motion/i });
    await expect(motion).toBeVisible();
    await motion.check();
    await expect(page.locator("html")).toHaveAttribute("data-motion", "reduced");
    await page.reload();
    await expect(motion).toBeChecked();
    await expect(page.locator("html")).toHaveAttribute("data-motion", "reduced");
    await motion.uncheck();
    await expect(page.locator("html")).toHaveAttribute("data-motion", "auto");
  });
});
