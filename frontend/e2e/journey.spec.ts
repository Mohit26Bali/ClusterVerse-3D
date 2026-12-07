import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// Fisher's Iris measurements with three cells deliberately blanked.
const IRIS = fileURLToPath(new URL("./fixtures/iris-with-gaps.csv", import.meta.url));

function watchForErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    // Refused requests (such as unhandled gaps) are expected and shown in the interface.
    if (message.type() === "error" && !message.text().startsWith("Failed to load resource")) {
      errors.push(message.text());
    }
  });
  return errors;
}

const chart = (page: Page, name: string | RegExp) =>
  page.getByRole("figure", { name }).and(page.locator('[data-state="rendered"]'));

/** Every drawn chart is as wide as its container, within a few pixels. */
async function expectChartsToFit(page: Page) {
  await expect
    .poll(
      () =>
        page.evaluate(() =>
          [...document.querySelectorAll("figure[data-state=rendered]")]
            .map((figure) => ({
              name: figure.getAttribute("aria-label"),
              container: Math.round(figure.getBoundingClientRect().width),
              drawn: Math.round(figure.querySelector(".main-svg")?.getBoundingClientRect().width ?? 0),
            }))
            .filter((size) => Math.abs(size.container - size.drawn) > 3),
        ),
      { timeout: 10_000 },
    )
    .toEqual([]);
}

async function expectAccessible(page: Page) {
  // Plotly's generated markup is covered by the data tables offered beside each chart.
  const results = await new AxeBuilder({ page }).exclude(".js-plotly-plot").analyze();
  expect(results.violations).toEqual([]);
}

test("a real upload goes through inspection, preprocessing and all three algorithms", async ({ page }) => {
  test.setTimeout(300_000);
  const errors = watchForErrors(page);

  await test.step("upload", async () => {
    await page.goto("/data");
    await page.getByLabel("Data file").setInputFiles(IRIS);
    await page.getByRole("button", { name: "Upload", exact: true }).click();
    await expect(page.getByText("150 rows × 5 columns").first()).toBeVisible();
    await expect(page.getByRole("group", { name: "Dataset preview" })).toContainText("setosa");
    await expect(page.getByText("missing", { exact: true }).first()).toBeVisible();
  });

  await test.step("inspect", async () => {
    await page.getByRole("button", { name: "Columns", exact: true }).click();
    await expect(page.getByRole("group", { name: "Column profile" })).toContainText("1 (0.7%)");
    await page.getByRole("button", { name: "Distributions" }).click();
    await expect(chart(page, "Histogram of sepal_length")).toBeVisible();
    await page.getByRole("button", { name: "Correlation" }).click();
    await expect(chart(page, "Correlation heatmap")).toBeVisible();
    await page.getByRole("button", { name: "Outliers" }).click();
    await expect(page.getByRole("group", { name: "Outlier counts" })).toBeVisible();
  });

  await test.step("preprocess without anything applied silently", async () => {
    await page.getByRole("button", { name: "Preprocessing" }).click();
    await expect(page.getByText("Choose a scaling method to see its effect.")).toBeVisible();
    await page.getByRole("radio", { name: /Standard/ }).check();
    await expect(page.getByRole("alert")).toContainText("3 missing value(s)");
    await page.getByLabel("Missing values").selectOption("median");
    await expect(page.getByText("3 value(s) were replaced by the feature median.")).toBeVisible();
    await expect(chart(page, "Histogram of sepal_length after preprocessing")).toBeVisible();
    await expect(page.getByRole("banner")).toContainText("missing: median · scaling: Standard");
    await expectAccessible(page);
  });

  const summary = page.getByLabel("Result summary");
  const run = () => page.getByRole("button", { name: "Run clustering" }).click();

  await test.step("K-Means", async () => {
    await page.getByRole("link", { name: "Continue to Algorithm Lab" }).click();
    await page.getByRole("button", { name: "Explore k" }).click();
    await expect(chart(page, "Silhouette against k")).toBeVisible({ timeout: 90_000 });
    await page.getByRole("button", { name: "Use k = 2", exact: true }).click();
    await expect(page.getByLabel("Clusters (k)")).toHaveValue("2");
    await page.getByLabel("Clusters (k)").fill("3");
    await run();
    await expect(summary).toContainText("Inertia", { timeout: 90_000 });
    await expect(chart(page, "Cluster scatter plot")).toBeVisible({ timeout: 60_000 });
    await expect(page.getByRole("group", { name: "Centroid positions" })).toContainText("petal_length");
    await page.getByRole("button", { name: "3D" }).click();
    await expect(chart(page, "Cluster scatter plot").locator("canvas").first()).toBeVisible({ timeout: 60_000 });
    await page.getByLabel("View as table").check();
    await expect(page.getByRole("group", { name: "First 100 plotted points" })).toContainText("PC1");
    await expectAccessible(page);

    await page.getByLabel("Clusters (k)").fill("4");
    await expect(page.getByText("These results are from earlier settings.")).toBeVisible();
  });

  await test.step("DBSCAN", async () => {
    await page.getByRole("button", { name: "DBSCAN", exact: true }).click();
    await page.getByLabel("Epsilon (ε)").fill("0.6");
    await page.getByRole("button", { name: "Draw curve" }).click();
    await expect(chart(page, "Sorted k-distance curve")).toBeVisible({ timeout: 60_000 });
    await run();
    await expect(summary).toContainText("Noise", { timeout: 60_000 });
    await expect(summary).toContainText("Core / border");
    await expect(summary).toContainText("excluded");
    await expect(chart(page, "Cluster scatter plot")).toBeVisible({ timeout: 60_000 });
  });

  await test.step("hierarchical", async () => {
    await page.getByRole("button", { name: "Hierarchical", exact: true }).click();
    await run();
    await expect(chart(page, "Dendrogram")).toBeVisible({ timeout: 60_000 });
    await expect(page.getByText(/The line cuts the tree into 3 clusters/)).toBeVisible();
  });

  await test.step("results survive moving between sections", async () => {
    await page.getByRole("link", { name: "Overview" }).click();
    await expect(page.getByText("Continue your work")).toBeVisible();
    await page.getByRole("link", { name: "Algorithm Lab" }).click();
    await expect(summary).toContainText("Inertia");
  });

  await test.step("narrow screen", async () => {
    await page.setViewportSize({ width: 375, height: 800 });
    // Charts resize a moment after the window does. On failure, name the widest culprits.
    await expect
      .poll(() =>
        page.evaluate(() => {
          const width = document.documentElement.clientWidth;
          if (document.documentElement.scrollWidth <= width) return [];
          return [...document.querySelectorAll("body *")]
            .filter((el) => el.getBoundingClientRect().right > width + 1)
            .filter((el) => (el.parentElement?.getBoundingClientRect().right ?? 0) <= width + 1)
            .slice(0, 8)
            .map((el) => `${el.tagName} "${el.getAttribute("class")}" in "${el.parentElement?.getAttribute("class")}" right=${Math.round(el.getBoundingClientRect().right)}`);
        }),
      )
      .toEqual([]);
    await expectChartsToFit(page);
    await page.screenshot({ path: "test-results/narrow.png", fullPage: true });
    await page.setViewportSize({ width: 1440, height: 900 });
    await expect(chart(page, "Cluster scatter plot")).toBeVisible();
    await expectChartsToFit(page);
    await page.screenshot({ path: "test-results/lab.png", fullPage: true });
  });

  expect(errors).toEqual([]);
});

test("an impossible request is explained, and the input is kept", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Use Synthetic blobs" }).click();
  await page.getByRole("button", { name: "Preprocessing" }).click();
  await page.getByRole("radio", { name: /Standard/ }).check();
  await page.getByRole("link", { name: "Continue to Algorithm Lab" }).click();

  await page.getByLabel("Clusters (k)").fill("5000");
  await page.getByRole("button", { name: "Run clustering" }).click();

  await expect(page.getByRole("alert")).toContainText("k must not exceed", { timeout: 90_000 });
  await expect(page.getByLabel("Clusters (k)")).toHaveValue("5000");
});
