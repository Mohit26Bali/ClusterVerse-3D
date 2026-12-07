// Vitest fails to start when Windows reports the working directory with a lower-case drive
// letter (it loads itself twice). Run it from the path as the file system spells it.
import { spawnSync } from "node:child_process";
import { realpathSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = realpathSync.native(fileURLToPath(new URL("..", import.meta.url)));
const args = process.argv.slice(2);
const result = spawnSync(
  process.execPath,
  [join(root, "node_modules", "vitest", "vitest.mjs"), ...(args.length ? args : ["run"])],
  { cwd: root, stdio: ["inherit", "inherit", "inherit"] },
);
process.exit(result.status ?? 1);
