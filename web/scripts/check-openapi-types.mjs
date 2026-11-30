import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(scriptDir, "..");
const openapiPath = path.join(webDir, "openapi.json");
const generatedPath = path.join(webDir, "src", "api", "openapi.d.ts");

if (!fs.existsSync(openapiPath)) {
  console.error(`Missing OpenAPI snapshot at ${openapiPath}`);
  process.exit(1);
}
if (!fs.existsSync(generatedPath)) {
  console.error(`Missing generated API types at ${generatedPath}. Run 'npm run generate:api'.`);
  process.exit(1);
}

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "gar-openapi-check-"));
const tmpOut = path.join(tmpDir, "openapi.d.ts");

try {
  const cliPath = path.join(webDir, "node_modules", "openapi-typescript", "bin", "cli.js");
  execFileSync(process.execPath, [cliPath, openapiPath, "-o", tmpOut], {
    cwd: webDir,
    stdio: "pipe",
  });

  const normalize = (text) => text.replace(/\r\n/g, "\n");
  const expected = normalize(fs.readFileSync(tmpOut, "utf8"));
  const actual = normalize(fs.readFileSync(generatedPath, "utf8"));

  if (expected !== actual) {
    console.error(
      "web/src/api/openapi.d.ts is out of date with web/openapi.json.\n" +
        "Run 'npm run generate:api' inside web/ to regenerate OpenAPI TypeScript types.",
    );
    process.exit(1);
  }
  console.log("OK: web/src/api/openapi.d.ts matches web/openapi.json.");
} finally {
  fs.rmSync(tmpDir, { recursive: true, force: true });
}
