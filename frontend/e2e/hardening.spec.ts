import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// Fisher's Iris measurements, in a workbook with a second sheet.
const WORKBOOK = fileURLToPath(new URL("./fixtures/iris.xlsx", import.meta.url));
const long = { timeout: 120_000 };

const chart = (page: Page, name: string) =>
  page.getByRole("figure", { name, exact: true }).and(page.locator('[data-state="rendered"]'));

const nav = (page: Page, name: string) =>
  page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name }).click();

/** No accessibility violations, and nothing wider than the screen at desktop and phone widths. */
async function audit(page: Page, label: string) {
  await test.step(`audit ${label}`, async () => {
    for (const viewport of [{ width: 1280, height: 800 }, { width: 375, height: 800 }]) {
      await page.setViewportSize(viewport);
      await expect
        .poll(() => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), {
          message: `${label} scrolls sideways at ${viewport.width}px`,
          timeout: 10_000,
        })
        .toBe(0);
      const results = await new AxeBuilder({ page }).exclude(".js-plotly-plot").analyze();
      expect(results.violations, `${label} at ${viewport.width}px`).toEqual([]);
    }
    await page.setViewportSize({ width: 1280, height: 800 });
  });
}

test("an Excel upload, and every screen with results is accessible and fits a phone", async ({ page }) => {
  test.setTimeout(420_000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));

  await page.goto("/data");
  await page.getByLabel("Data file").setInputFiles(WORKBOOK);
  await page.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(page.getByText("Excel sheet “measurements”", { exact: false })).toBeVisible();
  await expect(page.getByText("Other sheets are not included: notes.", { exact: false })).toBeVisible();
  await audit(page, "data preview");

  await page.getByRole("button", { name: "Preprocessing" }).click();
  await page.getByRole("radio", { name: /Standard/ }).check();
  await expect(chart(page, "Histogram of sepal_length after preprocessing")).toBeVisible();
  await audit(page, "preprocessing");

  await nav(page, "Algorithm Lab");
  await page.getByRole("button", { name: "DBSCAN", exact: true }).click();
  await page.getByLabel("Epsilon (ε)").fill("0.6");
  await page.getByRole("button", { name: "Run clustering" }).click();
  await expect(chart(page, "Cluster scatter plot")).toBeVisible(long);
  await audit(page, "DBSCAN result");

  await page.getByRole("button", { name: "Learn step by step" }).click();
  await page.getByRole("button", { name: "Record a run" }).click();
  await expect(chart(page, "DBSCAN simulator")).toBeVisible(long);
  await audit(page, "DBSCAN simulator");
  await page.getByRole("button", { name: "Hierarchical", exact: true }).click();
  await page.getByRole("button", { name: "Record a run" }).click();
  await expect(chart(page, "Distance matrix")).toBeVisible(long);
  await audit(page, "hierarchical simulator");

  await nav(page, "Visual Lab");
  await page.getByRole("button", { name: "Compute projection" }).click();
  await expect(chart(page, "Projection scatter plot")).toBeVisible(long);
  await audit(page, "Visual Lab");

  await nav(page, "Comparison Studio");
  await page.getByRole("button", { name: "Compare algorithms" }).click();
  await expect(chart(page, "Hierarchical clusters")).toBeVisible(long);
  await audit(page, "Comparison Studio");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("button", { name: "Saved" })).toBeVisible();

  await nav(page, "Experiment History");
  await page.getByRole("button", { name: "Open Algorithm comparison" }).click();
  await expect(chart(page, "K-Means clusters")).toBeVisible(long);
  await audit(page, "reopened experiment");

  await nav(page, "Settings");
  await audit(page, "Settings");
  expect(errors).toEqual([]);
});

test("the keyboard reaches the content and the navigation", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Overview" })).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Data Explorer" })).toBeVisible();
});

test("the neon theme can be switched, is remembered, and passes the same audit", async ({ page }) => {
  test.setTimeout(300_000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const theme = () => page.evaluate(() => document.documentElement.dataset.theme);

  await page.goto("/");
  expect(await theme()).toBe("standard");
  await page.getByRole("button", { name: "Neon theme: off" }).click();
  await expect.poll(theme).toBe("neon");
  await page.reload();
  expect(await theme()).toBe("neon");
  await expect(page.getByRole("button", { name: "Neon theme: on" })).toHaveAttribute("aria-pressed", "true");
  await audit(page, "neon overview");

  await page.getByRole("button", { name: "Use Iris measurements" }).click();
  await audit(page, "neon data");
  await page.getByRole("button", { name: "Preprocessing" }).click();
  await page.getByRole("radio", { name: /Standard/ }).check();
  await expect(chart(page, "Histogram of sepal length (cm) after preprocessing")).toBeVisible();
  await audit(page, "neon preprocessing");

  await nav(page, "Algorithm Lab");
  await page.getByRole("button", { name: "Run clustering" }).click();
  await expect(chart(page, "Cluster scatter plot")).toBeVisible(long);
  await audit(page, "neon K-Means result");

  await nav(page, "Comparison Studio");
  await page.getByRole("button", { name: "Compare algorithms" }).click();
  await expect(chart(page, "Hierarchical clusters")).toBeVisible(long);
  await audit(page, "neon comparison");

  await nav(page, "Settings");
  await page.getByRole("button", { name: "Standard", exact: true }).click();
  await expect.poll(theme).toBe("standard");
  await audit(page, "settings after switching back");
  expect(errors).toEqual([]);
});
