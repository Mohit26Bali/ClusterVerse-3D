import { existsSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

// The backend runs in the `clusterverse` conda environment. Override with CLUSTERVERSE_PYTHON.
const condaPython = "C:/ProgramData/anaconda3/envs/clusterverse/python.exe";
const python = process.env.CLUSTERVERSE_PYTHON ?? (existsSync(condaPython) ? condaPython : "python");

const API = "http://127.0.0.1:8100";
const APP = "http://localhost:5273";

export default defineConfig({
  testDir: "e2e",
  forbidOnly: !!process.env.CI,
  use: { baseURL: APP, trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `"${python}" -E -s -m uvicorn app.main:app --host 127.0.0.1 --port 8100`,
      cwd: "../backend",
      // Keep test uploads away from the developer's data.
      env: {
        CLUSTERVERSE_DATA_DIR: "../frontend/.e2e-data",
        CLUSTERVERSE_ALLOWED_ORIGINS: JSON.stringify([APP]),
      },
      url: `${API}/api/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    // Tests run against a production build; the "e2e" mode adds the rendering check route.
    {
      command: "npm run preview:e2e",
      url: APP,
      env: { CLUSTERVERSE_API_URL: API, CLUSTERVERSE_PREVIEW_PORT: "5273" },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
