import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const e2eDir = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(e2eDir, "..");
const repoRoot = path.resolve(webDir, "..");

const pythonExe = path.join(repoRoot, ".venv", "Scripts", "python.exe");
const opaExe = path.join(repoRoot, ".venv", "Scripts", "opa.exe");
const viteCli = path.join(webDir, "node_modules", "vite", "bin", "vite.js");
const playwrightCli = path.join(webDir, "node_modules", "@playwright", "test", "cli.js");
const dbOracleScript = path.join(e2eDir, "db_oracle.py");

function getFreePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      if (addr && typeof addr === "object") {
        const { port } = addr;
        server.close(() => resolve(port));
      } else {
        server.close(() => reject(new Error("Could not allocate localhost port.")));
      }
    });
  });
}

async function waitForHttp(url, expectedStatus = 200, timeoutMs = 20000, validateBody) {
  const deadline = Date.now() + timeoutMs;
  let lastError = "timeout";
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url);
      if (res.status === expectedStatus) {
        if (!validateBody || (await validateBody(res))) {
          return;
        }
        lastError = `validation failed for ${url}`;
      } else {
        lastError = `HTTP ${res.status} from ${url}`;
      }
    } catch (err) {
      lastError = err instanceof Error ? err.message : String(err);
    }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error(`Timed out waiting for ${url}: ${lastError}`);
}

function resolveDisposableDatabaseUrl() {
  const configured = (process.env.GAR_TEST_DATABASE_URL ?? "").trim();
  if (!configured) {
    throw new Error(
      "GAR_TEST_DATABASE_URL is required and must point to an isolated *_test database (e.g. gar_e2e_test). Refusing to fall back to the 'gar' dev/demo database.",
    );
  }
  let parsed;
  try {
    parsed = new URL(configured);
  } catch {
    throw new Error("GAR_TEST_DATABASE_URL is malformed; expected postgresql+psycopg://.../<db_name>.");
  }
  const host = parsed.hostname.trim().toLowerCase().replace(/^\[|\]$/g, "");
  const dbName = parsed.pathname.replace(/^\/+/, "").split("?")[0].trim().toLowerCase();
  if (!host || !dbName) {
    throw new Error("GAR_TEST_DATABASE_URL must include a hostname and database name.");
  }
  if (!["127.0.0.1", "localhost", "::1"].includes(host)) {
    throw new Error(
      `Refusing to run E2E against non-local host '${host}'. Only local loopback (127.0.0.1, localhost, ::1) is permitted.`,
    );
  }
  if (["gar", "postgres", "template0", "template1"].includes(dbName) || !dbName.endsWith("_test")) {
    throw new Error(
      `Refusing to run E2E against non-test database '${dbName}'. Use an isolated *_test database such as gar_e2e_test.`,
    );
  }
  return { dsn: configured, wslKeepalive: null };
}

function terminateChild(proc) {
  if (!proc || proc.killed) {
    return;
  }
  try {
    proc.kill("SIGTERM");
  } catch {
    // ignore cleanup error
  }
}

async function main() {
  if (!fs.existsSync(pythonExe)) {
    throw new Error(`Missing backend virtualenv Python at ${pythonExe}`);
  }
  if (!fs.existsSync(opaExe)) {
    throw new Error(`Missing OPA binary at ${opaExe}`);
  }

  const { dsn, wslKeepalive } = resolveDisposableDatabaseUrl();
  const basePythonEnv = {
    ...process.env,
    PYTHONPATH: repoRoot,
    GAR_TEST_DATABASE_URL: dsn,
  };

  let opaProc = null;
  let apiProc = null;
  let viteProc = null;

  try {
    // 1. Apply migrations, truncate local data, and seed deterministic scripted baseline.
    execFileSync(pythonExe, [dbOracleScript, "reset_seed"], {
      cwd: repoRoot,
      env: basePythonEnv,
      stdio: "inherit",
    });

    const opaPort = await getFreePort();
    const apiPort = await getFreePort();
    const webPort = await getFreePort();

    const opaUrl = `http://127.0.0.1:${opaPort}`;
    const apiUrl = `http://127.0.0.1:${apiPort}`;
    const webUrl = `http://127.0.0.1:${webPort}`;

    // 2. Start live OPA with expense Rego policies.
    opaProc = spawn(opaExe, ["run", "--server", `--addr=127.0.0.1:${opaPort}`, path.join(repoRoot, "policies", "gar")], {
      cwd: repoRoot,
      stdio: "pipe",
    });
    await waitForHttp(`${opaUrl}/health`, 200, 15_000);

    // 3. Start FastAPI backend in deterministic scripted mode with auto-execution enabled.
    apiProc = spawn(
      pythonExe,
      ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(apiPort)],
      {
        cwd: repoRoot,
        env: {
          ...basePythonEnv,
          GAR_ENVIRONMENT: "test",
          GAR_AUTH_MODE: "synthetic_fixture_only",
          GAR_ALLOW_DEV_IDENTITY_FIXTURE: "true",
          GAR_OPA_URL: opaUrl,
          GAR_OPA_POLICY_PATH: "gar/expense/decision",
          GAR_DATABASE_URL: dsn,
          GAR_MODEL_PROVIDER: "scripted",
          GAR_MODEL_NAME: "scripted-deterministic-v1",
          GAR_MODEL_API_KEY: "",
          GAR_AUTO_EXECUTE_RUNS: "true",
          GAR_RUN_RECOVERY_ON_STARTUP: "false",
          GAR_LOG_LEVEL: "WARNING",
        },
        stdio: "pipe",
      },
    );
    await waitForHttp(`${apiUrl}/health/ready`, 200, 20_000, async (res) => {
      const json = await res.json();
      return json?.status === "ready";
    });

    // 4. Start Vite dev server proxying /v1 and /health to the ephemeral FastAPI port.
    viteProc = spawn(
      process.execPath,
      [viteCli, "--host", "127.0.0.1", "--port", String(webPort), "--strictPort", "--bypass-lock"],
      {
        cwd: webDir,
        env: {
          ...process.env,
          GAR_API_PROXY_TARGET: apiUrl,
        },
        stdio: "pipe",
      },
    );
    await waitForHttp(`${webUrl}/runs`, 200, 20_000);

    // 5. Execute Playwright browser suite with user-supplied CLI args (if any).
    const extraArgs = process.argv.slice(2);
    const pwStatus = await new Promise((resolve, reject) => {
      const pw = spawn(
        process.execPath,
        [playwrightCli, "test", ...extraArgs],
        {
          cwd: webDir,
          env: {
            ...basePythonEnv,
            GAR_E2E_BASE_URL: webUrl,
            GAR_E2E_API_URL: apiUrl,
          },
          stdio: "inherit",
        },
      );
      pw.on("error", reject);
      pw.on("exit", (code) => resolve(code ?? 1));
    });

    process.exitCode = pwStatus;
  } finally {
    terminateChild(viteProc);
    terminateChild(apiProc);
    terminateChild(opaProc);
    try {
      // Leave the disposable database reset to clean seeded state after E2E finishes.
      execFileSync(pythonExe, [dbOracleScript, "reset_seed"], {
        cwd: repoRoot,
        env: { ...process.env, GAR_TEST_DATABASE_URL: dsn },
        stdio: "ignore",
      });
    } catch {
      // ignore cleanup error if DB wasn't reachable
    }
    terminateChild(wslKeepalive);
  }
}

await main();
