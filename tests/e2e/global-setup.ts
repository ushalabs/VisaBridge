import { execSync } from "node:child_process";
import path from "node:path";

// Loads labelled synthetic Visa Bulletin and scheduling data into the running local stack (dev/test only).
export default function globalSetup() {
  const cmd = process.env.E2E_SEED_CMD ?? "docker compose exec -T api python -m app.cli seed-sources";
  if (cmd === "none") return;
  execSync(cmd, { cwd: path.resolve(__dirname, "../.."), stdio: "inherit" });
}
