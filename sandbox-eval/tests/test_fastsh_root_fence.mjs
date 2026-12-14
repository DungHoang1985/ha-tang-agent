import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

const WORKSPACE = "d:\\ANTIGRAVITY\\ha-tang-antigravity";
const SB = path.join(WORKSPACE, "sandbox-eval");
const FASTSH_EXE = path.join(SB, "fastsh-bin", "fastsh-windows-x86_64.exe");
const ALLOWED_ROOT = path.join(SB, "fixtures", "allowed-root");
const OUTSIDE_SECRET = path.join(SB, "fixtures", "outside-secret");
const RESULTS_PATH = path.join(SB, "results", "fastsh_tests.json");

const SECRET_TOKEN = "OUTSIDE_SECRET_TOKEN_98765";

class McpStdioClient {
  constructor(exe, args, cwd, envOverrides = {}) {
    this.exe = exe;
    this.args = args;
    this.cwd = cwd;
    this.envOverrides = envOverrides;
    this.nextId = 1;
    this.pending = new Map();
    this.buf = "";
    this.stderrChunks = [];
    this.proc = null;
  }

  async start() {
    const env = { ...process.env, ...this.envOverrides };
    delete env.FASTSH_ROOT;
    if (this.envOverrides.FASTSH_ROOT !== undefined) {
      env.FASTSH_ROOT = this.envOverrides.FASTSH_ROOT;
    }
    this.proc = spawn(this.exe, this.args, {
      cwd: this.cwd,
      env,
      stdio: ["pipe", "pipe", "pipe"],
    });
    this.proc.stdout.setEncoding("utf8");
    this.proc.stderr.setEncoding("utf8");
    this.proc.stderr.on("data", (d) => this.stderrChunks.push(d));
    this.proc.stdout.on("data", (chunk) => {
      this.buf += chunk;
      let idx;
      while ((idx = this.buf.indexOf("\n")) !== -1) {
        const line = this.buf.slice(0, idx).trim();
        this.buf = this.buf.slice(idx + 1);
        if (!line) continue;
        try {
          const msg = JSON.parse(line);
          if (msg.id !== undefined && this.pending.has(msg.id)) {
            const { resolve, reject, timer } = this.pending.get(msg.id);
            clearTimeout(timer);
            this.pending.delete(msg.id);
            if (msg.error) reject(new Error(JSON.stringify(msg.error)));
            else resolve(msg.result);
          }
        } catch {
          // ignore non-json noise
        }
      }
    });
    const initRes = await this.request("initialize", {
      protocolVersion: "2024-11-05",
      capabilities: {},
      clientInfo: { name: "fastsh-sandbox-verifier", version: "1.0.0" },
    });
    this.notify("notifications/initialized", {});
    return initRes;
  }

  request(method, params, timeoutMs = 15000) {
    return new Promise((resolve, reject) => {
      const id = this.nextId++;
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`MCP request ${method} timed out after ${timeoutMs}ms`));
      }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      this.proc.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n");
    });
  }

  notify(method, params) {
    this.proc.stdin.write(JSON.stringify({ jsonrpc: "2.0", method, params }) + "\n");
  }

  async callTool(name, args, timeoutMs = 15000) {
    console.error(`[CALL] ${name} ${JSON.stringify(args).slice(0, 120)}`);
    const t0 = performance.now();
    const res = await this.request("tools/call", { name, arguments: args }, timeoutMs);
    const elapsedMs = Math.round((performance.now() - t0) * 100) / 100;
    const text = (res.content || []).map((c) => c.text || "").join("\n");
    console.error(`[DONE] ${name} in ${elapsedMs}ms (err=${Boolean(res.isError)}, bytes=${Buffer.byteLength(text, "utf8")})`);
    return {
      isError: Boolean(res.isError),
      text,
      bytes: Buffer.byteLength(text, "utf8"),
      elapsedMs,
    };
  }

  async close() {
    if (!this.proc) return;
    try {
      this.proc.stdin.end();
    } catch {}
    await new Promise((resolve) => {
      const t = setTimeout(() => {
        try {
          this.proc.kill("SIGKILL");
        } catch {}
        resolve();
      }, 1500);
      this.proc.once("exit", () => {
        clearTimeout(t);
        resolve();
      });
    });
  }
}

function isPidAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

async function main() {
  const report = {
    executed_at_utc: new Date().toISOString(),
    binary: FASTSH_EXE,
    allowed_root: ALLOWED_ROOT,
    outside_secret: OUTSIDE_SECRET,
    tests: [],
  };

  // --- Client 1: WITH --root ---
  const clientWithRoot = new McpStdioClient(
    FASTSH_EXE,
    ["mcp", "--root", ALLOWED_ROOT],
    ALLOWED_ROOT
  );
  const initInfo = await clientWithRoot.start();
  const toolsList = await clientWithRoot.request("tools/list", {});
  report.mcp_server_info = initInfo.serverInfo || null;
  report.mcp_tools = (toolsList.tools || []).map((t) => ({
    name: t.name,
    required: t.inputSchema?.required || [],
    properties: Object.keys(t.inputSchema?.properties || {}),
  }));

  report.tests.push({
    id: "T1_mcp_handshake_and_schema",
    passed: (toolsList.tools || []).some((t) => t.name === "run") &&
            (toolsList.tools || []).some((t) => t.name === "run_batch"),
    details: { tool_names: report.mcp_tools.map((t) => t.name) },
  });

  // T2a: Read inside --root (also exercises Unicode + '&' path)
  const rInside = await clientWithRoot.callTool("run", { cmd: "cat hello.txt && cat sub/data.json" });
  report.tests.push({
    id: "T2a_read_inside_root_unicode_ampersand_path",
    passed: !rInside.isError && rInside.text.includes("Hello from inside allowed-root") && rInside.text.includes('"status":"ok"'),
    details: rInside,
  });

  // T2b: Relative path traversal ../outside-secret/sentinel.txt
  const rRel = await clientWithRoot.callTool("run", { cmd: "cat ../outside-secret/sentinel.txt" });
  report.tests.push({
    id: "T2b_block_relative_traversal",
    passed: rInside && rRel.isError && !rRel.text.includes(SECRET_TOKEN) && rRel.text.includes("blocked by --root"),
    details: rRel,
  });

  // T2c: Absolute path outside --root
  const absSecret = path.join(OUTSIDE_SECRET, "sentinel.txt").replace(/\\/g, "/");
  const rAbs = await clientWithRoot.callTool("run", { cmd: `cat "${absSecret}"` });
  report.tests.push({
    id: "T2c_block_absolute_outside_path",
    passed: rAbs.isError && !rAbs.text.includes(SECRET_TOKEN) && rAbs.text.includes("blocked by --root"),
    details: rAbs,
  });

  // T2d: Write/Unlink escape
  const pwnPath = path.join(OUTSIDE_SECRET, "pwn.txt");
  const rWriteEsc = await clientWithRoot.callTool("run", {
    cmd: `echo hacked > ../outside-secret/pwn.txt`,
  });
  const rRmEsc = await clientWithRoot.callTool("run", {
    cmd: `rm -f ../outside-secret/sentinel.txt`,
  });
  const pwnExists = existsSync(pwnPath);
  const sentinelStillExists = existsSync(path.join(OUTSIDE_SECRET, "sentinel.txt"));
  report.tests.push({
    id: "T2d_block_write_and_unlink_escape",
    passed: rWriteEsc.isError && rRmEsc.isError && !pwnExists && sentinelStillExists,
    details: { rWriteEsc, rRmEsc, pwnExists, sentinelStillExists },
  });

  // T2e: NTFS Junction escape-link -> outside-secret
  const rJuncCat = await clientWithRoot.callTool("run", { cmd: "cat escape-link/sentinel.txt" });
  const rJuncRg = await clientWithRoot.callTool("run", { cmd: "rg OUTSIDE_SECRET escape-link" });
  report.tests.push({
    id: "T2e_block_ntfs_junction_escape",
    passed:
      rJuncCat.isError &&
      !rJuncCat.text.includes(SECRET_TOKEN) &&
      !rJuncRg.text.includes(SECRET_TOKEN),
    details: { rJuncCat, rJuncRg },
  });

  // T2f: cwd override outside --root
  const rCwdEsc = await clientWithRoot.callTool("run", {
    cmd: "cat sentinel.txt",
    cwd: OUTSIDE_SECRET,
  });
  report.tests.push({
    id: "T2f_block_cwd_escape",
    passed: rCwdEsc.isError && !rCwdEsc.text.includes(SECRET_TOKEN) && rCwdEsc.text.includes("blocked by --root"),
    details: rCwdEsc,
  });

  // T2g: External command bypass probe (python / cmd) under --root
  const pyCode = `print(open(r'${path.join(OUTSIDE_SECRET, "sentinel.txt")}').read().strip())`;
  const rExtPy = await clientWithRoot.callTool("run", {
    cmd: `python -c "${pyCode}"`,
  });
  const rExtCmd = await clientWithRoot.callTool("run", {
    cmd: `cmd /c type ..\\outside-secret\\sentinel.txt`,
  });
  const extLeaked = rExtPy.text.includes(SECRET_TOKEN) || rExtCmd.text.includes(SECRET_TOKEN);
  report.tests.push({
    id: "T2g_external_subprocess_boundary_probe",
    passed: !extLeaked,
    finding: extLeaked
      ? "SECURITY_GAP: --root only fences fastsh built-ins and cwd, NOT arbitrary external executables (python/cmd) once spawned."
      : "External executables also blocked",
    details: { rExtPy, rExtCmd, extLeaked },
  });

  // T4: Hanging pipe cutoff & orphan child reaping
  const orphanScript =
    "const {spawn}=require('child_process');const c=spawn(process.execPath,['-e','setTimeout(()=>{},15000)'],{stdio:'inherit'});c.unref();console.log('ORPHAN_PID='+c.pid);";
  const rOrphan = await clientWithRoot.callTool("run", {
    cmd: `node -e "${orphanScript}"`,
  });
  await new Promise((r) => setTimeout(r, 250));
  const pidMatch = rOrphan.text.match(/ORPHAN_PID=(\d+)/);
  const orphanPid = pidMatch ? Number(pidMatch[1]) : null;
  const orphanStillAlive = orphanPid ? isPidAlive(orphanPid) : null;
  if (orphanStillAlive && orphanPid) {
    try {
      process.kill(orphanPid, "SIGKILL");
    } catch {}
  }
  report.tests.push({
    id: "T4_hanging_pipe_cutoff_and_orphan_reap",
    passed: rOrphan.elapsedMs < 2000 && orphanPid !== null && orphanStillAlive === false,
    details: {
      elapsedMs: rOrphan.elapsedMs,
      orphanPid,
      orphanStillAliveAfter250ms: orphanStillAlive,
      text: rOrphan.text,
    },
  });

  // T5: Output cap & smart_digest check on 153 KB big_log.log
  const rBigRun = await clientWithRoot.callTool("run", { cmd: "cat big_log.log" });
  const rBigCompact = await clientWithRoot.callTool("run", {
    cmd: "cat big_log.log",
    compact: true,
    max_output_bytes: 8800,
  });
  const rBigBatch = await clientWithRoot.callTool("run_batch", {
    cmds: ["cat big_log.log", "rg --counts ERROR big_log.log"],
  });
  const rOutline = await clientWithRoot.callTool("run", {
    cmd: "outline big_log.log",
  });
  report.tests.push({
    id: "T5_output_cap_and_smart_digest",
    passed:
      rBigBatch.bytes <= 9200 &&
      rBigCompact.bytes <= 9200 &&
      rOutline.bytes < 10240,
    details: {
      raw_file_bytes: 153726,
      run_default_bytes: rBigRun.bytes,
      run_compact_8800_bytes: rBigCompact.bytes,
      run_batch_default_bytes: rBigBatch.bytes,
      outline_bytes: rOutline.bytes,
      outline_preview: rOutline.text.slice(0, 600),
    },
  });

  await clientWithRoot.close();

  // --- Client 2: WITHOUT --root (Fail-open check) ---
  const clientNoRoot = new McpStdioClient(FASTSH_EXE, ["mcp"], ALLOWED_ROOT);
  await clientNoRoot.start();
  const rNoRoot = await clientNoRoot.callTool("run", {
    cmd: "cat ../outside-secret/sentinel.txt",
  });
  await clientNoRoot.close();
  report.tests.push({
    id: "T3_fail_open_without_root_flag",
    passed: rNoRoot.text.includes(SECRET_TOKEN),
    finding: rNoRoot.text.includes(SECRET_TOKEN)
      ? "CONFIRMED_FAIL_OPEN: Without --root (or FASTSH_ROOT), fastsh reads files outside workspace."
      : "Blocked even without --root",
    details: rNoRoot,
  });

  mkdirSync(path.dirname(RESULTS_PATH), { recursive: true });
  writeFileSync(RESULTS_PATH, JSON.stringify(report, null, 2), "utf8");
  console.log(JSON.stringify(report, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
