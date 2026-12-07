import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("overview shows live backend versions", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByText("API connected")).toBeVisible();
  await expect(page.getByText("3.12.3")).toBeVisible();
  await expect(page.getByText("scikit-learn")).toBeVisible();
});

test("overview has no automatically detectable accessibility violations", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("API connected")).toBeVisible();

  const results = await new AxeBuilder({ page }).analyze();

  expect(results.violations).toEqual([]);
});

test("Plotly traces render, including WebGL, without page errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });

  await page.goto("/dev/rendering");

  for (const name of ["scatter3d", "scattergl", "heatmap"]) {
    const plot = page.getByTestId(name);
    await expect(plot).toHaveAttribute("data-state", "rendered", { timeout: 30_000 });
    await expect(plot.locator(".js-plotly-plot")).toBeVisible();
  }
  await expect(page.getByTestId("scatter3d").locator("canvas").first()).toBeVisible();
  await expect(page.getByText(/webgl is not supported/i)).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("layout does not scroll sideways on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto("/");
  await expect(page.getByText("API connected")).toBeVisible();

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );

  expect(overflow).toBe(0);
});
