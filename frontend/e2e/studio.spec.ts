import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const chart = (page: Page, name: string | RegExp) =>
  page.getByRole("figure", { name, exact: typeof name === "string" }).and(page.locator('[data-state="rendered"]'));

const nav = (page: Page, name: string) => page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name }).click();

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).exclude(".js-plotly-plot").analyze();
  expect(results.violations).toEqual([]);
}

test("projections, simulators, comparison and history work on real results", async ({ page }) => {
  test.setTimeout(420_000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && !message.text().startsWith("Failed to load resource")) errors.push(message.text());
  });
  const long = { timeout: 120_000 };

  await test.step("prepare Iris", async () => {
    await page.goto("/");
    await page.getByRole("button", { name: "Use Iris measurements" }).click();
    await page.getByRole("button", { name: "Preprocessing" }).click();
    await page.getByRole("radio", { name: /Standard/ }).check();
    await page.getByRole("link", { name: "Continue to Algorithm Lab" }).click();
  });

  await test.step("K-Means simulator shows real states", async () => {
    await page.getByRole("button", { name: "Learn step by step" }).click();
    await page.getByRole("button", { name: "Record a run" }).click();
    await expect(chart(page, "K-Means simulator")).toBeVisible(long);
    await expect(page.getByText("No point is assigned yet.")).toBeVisible();
    await page.getByRole("button", { name: "Next step" }).click();
    await expect(page.getByText(/Iteration 1, assignment/)).toBeVisible();
    await page.getByRole("button", { name: "Next step" }).click();
    await expect(page.getByText(/Iteration 1, update/)).toBeVisible();
    await page.getByRole("button", { name: "Previous step" }).click();
    await page.getByRole("button", { name: "Reset", exact: true }).click();
    await expect(page.getByText("Step 1 /")).toBeVisible();
    await expect(page.getByText("Check passed", { exact: false })).toBeVisible();
    await expectAccessible(page);
  });

  await test.step("DBSCAN simulator", async () => {
    await page.getByRole("button", { name: "DBSCAN", exact: true }).click();
    await page.getByLabel("Simulator ε").fill("0.7");
    await page.getByRole("button", { name: "Record a run" }).click();
    await expect(chart(page, "DBSCAN simulator")).toBeVisible(long);
    await page.getByRole("button", { name: "Next step" }).click();
    await expect(page.getByText(/point\(s\) within ε/)).toBeVisible();
    const slider = page.getByRole("slider", { name: "Step" });
    await slider.fill((await slider.getAttribute("max"))!);
    await expect(page.getByText(/never reached and are noise/)).toBeVisible();
    await expect(page.getByText("Check passed", { exact: false })).toBeVisible();
  });

  await test.step("hierarchical simulator", async () => {
    await page.getByRole("button", { name: "Hierarchical", exact: true }).click();
    await page.getByRole("button", { name: "Record a run" }).click();
    await expect(chart(page, "Hierarchical simulator")).toBeVisible(long);
    await expect(page.getByText("Every observation starts as its own cluster.", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Next step" }).click();
    await expect(page.getByText(/Merge 1: two clusters join at distance/)).toBeVisible();
    await expect(chart(page, "Simulator dendrogram")).toBeVisible();
    await expect(chart(page, "Distance matrix")).toBeVisible();
  });

  await test.step("run K-Means and save it", async () => {
    await page.getByRole("button", { name: "Run", exact: true }).click();
    await page.getByRole("button", { name: "K-Means", exact: true }).click();
    await page.getByRole("button", { name: "Run clustering" }).click();
    await expect(page.getByLabel("Result summary")).toContainText("Inertia", long);
    await page.getByRole("button", { name: "Run comparison" }).click();
    await expect(page.getByText("adjusted Rand index", { exact: false })).toBeVisible(long);
    await page.getByLabel("Experiment name").fill("Iris k=3");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByRole("button", { name: "Saved" })).toBeVisible();
  });

  await test.step("Visual Lab: PCA, t-SNE and UMAP", async () => {
    await nav(page, "Visual Lab");
    await page.getByRole("button", { name: "Compute projection" }).click();
    await expect(chart(page, "Projection scatter plot")).toBeVisible(long);
    await expect(chart(page, "Explained variance per component")).toBeVisible();
    await expect(page.getByRole("group", { name: "Loadings" })).toContainText("petal length");
    await page.getByLabel("Colour by").selectOption({ label: "K-Means clusters" });
    await page.getByLabel("Experiment name").fill("Iris with PCA");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByRole("button", { name: "Saved" })).toBeVisible();
    await page.getByLabel("Colour by").selectOption({ label: "sepal width (cm) (preprocessed)" });
    await expect(chart(page, "Projection scatter plot")).toBeVisible();
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Coordinates CSV" }).click();
    expect(readFileSync((await (await download).path())!, "utf8")).toMatch(/^row_index,pca_1,pca_2\n/);
    await expectAccessible(page);

    await page.getByRole("button", { name: "t-SNE", exact: true }).click();
    await page.getByRole("button", { name: "3D", exact: true }).click();
    await page.getByRole("button", { name: "Compute projection" }).click();
    await expect(page.getByText("KL divergence")).toBeVisible(long);
    await expect(chart(page, "Projection scatter plot").locator("canvas").first()).toBeVisible(long);

    await page.getByRole("button", { name: "UMAP", exact: true }).click();
    await page.getByRole("button", { name: "Compute projection" }).click();
    await expect(page.getByText(/UMAP · /)).toBeVisible(long);
    await page.getByText("Advanced: cluster the projected coordinates").click();
    await expect(page.getByRole("button", { name: "Run clustering" })).toHaveCount(0);
    await page.getByLabel("I understand and want to cluster the projection").check();
    await page.getByRole("button", { name: "Run clustering" }).click();
    await expect(chart(page, "Clustering of the projection")).toBeVisible(long);
  });

  await test.step("Comparison Studio", async () => {
    await nav(page, "Comparison Studio");
    await page.getByLabel("Held-out label column (optional)").selectOption("species");
    await page.getByRole("button", { name: "Compare algorithms" }).click();
    for (const name of ["K-Means clusters", "DBSCAN clusters", "Hierarchical clusters"]) {
      await expect(chart(page, name)).toBeVisible(long);
    }
    const metrics = page.getByRole("group", { name: "Metric comparison" });
    await expect(metrics).toContainText("Silhouette");
    await page.getByRole("button", { name: "Common subset" }).click();
    await expect(page.getByText("The algorithms themselves chose that subset.", { exact: false })).toBeVisible();
    await expect(page.getByRole("group", { name: "Agreement with the held-out column" })).toContainText("K-Means");
    await expectAccessible(page);
    await page.getByLabel("Experiment name").fill("Iris three ways");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByRole("button", { name: "Saved" })).toBeVisible();
  });

  await test.step("history: compare, reopen, export, rerun and delete", async () => {
    await nav(page, "Experiment History");
    const table = page.getByRole("group", { name: "Saved experiments" });
    await expect(table).toContainText("Iris three ways");
    await page.getByRole("checkbox", { name: "Select Iris k=3" }).check();
    await page.getByRole("checkbox", { name: "Select Iris with PCA" }).check();
    await page.getByRole("button", { name: "Compare selected (2)" }).click();
    await expect(page.getByRole("group", { name: "Agreement between saved runs" })).toContainText("1");
    await page.getByRole("button", { name: "Open Iris with PCA" }).click();
    await expect(chart(page, "Saved projection")).toBeVisible(long);
    await expectAccessible(page);

    const download = page.waitForEvent("download");
    await page.getByRole("link", { name: "Export Iris k=3 as CSV" }).click();
    expect(readFileSync((await (await download).path())!, "utf8")).toMatch(/^row_index,kmeans_cluster\n0,/);

    await page.getByRole("button", { name: "Run again with these settings" }).click();
    await expect(page.getByLabel("Result summary")).toContainText("Inertia", long);

    await nav(page, "Experiment History");
    await page.getByRole("button", { name: "Delete Iris three ways" }).click();
    await page.getByRole("button", { name: "Confirm delete" }).click();
    await expect(table).not.toContainText("Iris three ways");
  });

  await test.step("settings: delete everything", async () => {
    await nav(page, "Settings");
    await expect(page.getByRole("group", { name: "Server limits" })).toContainText("100,000");
    await expectAccessible(page);
    await page.getByRole("button", { name: "Delete my session data" }).click();
    await page.getByRole("button", { name: "Yes, delete everything" }).click();
    await expect(page.getByText("Everything was deleted.")).toBeVisible();
    await nav(page, "Experiment History");
    await expect(page.getByText("No saved experiments")).toBeVisible();
  });

  expect(errors).toEqual([]);
});
