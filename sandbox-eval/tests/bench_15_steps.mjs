import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

const WORKSPACE = "d:\\ANTIGRAVITY\\ha-tang-antigravity";
const SB = path.join(WORKSPACE, "sandbox-eval");
const FASTSH_EXE = path.join(SB, "fastsh-bin", "fastsh-windows-x86_64.exe");
const CM_SERVER = path.join(SB, "context-mode-pkg", "node_modules", "context-mode", "server.mjs");
const BENCH_REPO = path.join(SB, "fixtures", "bench-repo");
const CM_DATA = path.join(SB, "cm-data-bench");
const FAKE_HOME = path.join(SB, "fake-home");
const RESULTS_PATH = path.join(SB, "results", "benchmark_15_steps.json");

mkdirSync(CM_DATA, { recursive: true });

class McpClient {
  constructor(cmd, args, cwd, env = {}) {
    this.cmd = cmd;
    this.args = args;
    this.cwd = cwd;
    this.env = { ...process.env, ...env };
    this.nextId = 1;
    this.pending = new Map();
    this.buf = "";
    this.proc = null;
  }
  async start() {
    this.proc = spawn(this.cmd, this.args, {
      cwd: this.cwd,
      env: this.env,
      stdio: ["pipe", "pipe", "pipe"],
    });
    this.proc.stdout.setEncoding("utf8");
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
        } catch {}
      }
    });
    await this.request("initialize", {
      protocolVersion: "2024-11-05",
      capabilities: {},
      clientInfo: { name: "bench-harness", version: "1.0.0" },
    });
    this.notify("notifications/initialized", {});
  }
  request(method, params, timeoutMs = 20000) {
    return new Promise((resolve, reject) => {
      const id = this.nextId++;
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`MCP ${method} timed out`));
      }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      this.proc.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n");
    });
  }
  notify(method, params) {
    this.proc.stdin.write(JSON.stringify({ jsonrpc: "2.0", method, params }) + "\n");
  }
  async callTool(name, args) {
    const t0 = performance.now();
    const res = await this.request("tools/call", { name, arguments: args });
    const ms = Math.round((performance.now() - t0) * 100) / 100;
    const text = (res.content || []).map((c) => c.text || "").join("\n");
    return {
      isError: Boolean(res.isError),
      bytes: Buffer.byteLength(text, "utf8"),
      ms,
      preview: text.slice(0, 120),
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

const PS_STEPS = [
  { name: "S01_list_files", cmd: "Get-ChildItem -File | Select-Object Name, Length | Format-Table -AutoSize" },
  { name: "S02_count_lines", cmd: "Get-ChildItem -File | ForEach-Object { $c = (Get-Content -LiteralPath $_.FullName).Count; Write-Output \"$($_.Name): $c\" }" },
  { name: "S03_grep_log_timeout", cmd: "Select-String -Path 'big_log.log' -Pattern 'E_TIMEOUT' | ForEach-Object { \"$($_.LineNumber):$($_.Line)\" }" },
  { name: "S04_grep_fence_root", cmd: "Select-String -Path 'fence.rs' -Pattern 'check_path_within_root|blocked by --root' | ForEach-Object { \"$($_.LineNumber):$($_.Line)\" }" },
  { name: "S05_read_machine_facts", cmd: "Get-Content -LiteralPath 'machine_facts.json' -Raw" },
  { name: "S06_headings_2026_12_10", cmd: "Select-String -Path '2026-12-10.md' -Pattern '^#{1,3} ' | ForEach-Object { \"$($_.LineNumber):$($_.Line)\" }" },
  { name: "S07_inspect_deep_verif_raw", cmd: "Get-Content -LiteralPath 'deep_verification_pass3.json' -Raw" },
  { name: "S08_tail_big_log", cmd: "Get-Content -LiteralPath 'big_log.log' -Tail 30" },
  { name: "S09_grep_decide_security", cmd: "Select-String -Path 'decide.ts' -Pattern 'REQUIRE_SECURITY_ENV|POLICY_UNREADABLE' | ForEach-Object { \"$($_.LineNumber):$($_.Line)\" }" },
  { name: "S10_grep_search_zerohits", cmd: "Select-String -Path 'search.ts' -Pattern 'zeroHits|STORED_SOURCES' | ForEach-Object { \"$($_.LineNumber):$($_.Line)\" }" },
  { name: "S11_slice_fence_170_260", cmd: "(Get-Content -LiteralPath 'fence.rs')[169..259]" },
  { name: "S12_read_plan_md", cmd: "Get-Content -LiteralPath '00_KE_HOACH_TRIEN_KHAI_PHIEU_1.md' -Raw" },
  { name: "S13_extract_verified_shas", cmd: "$j = Get-Content -LiteralPath 'verified_evidence.json' -Raw | ConvertFrom-Json; $j.commits.'109cd1f', $j.commits.'143b33c' | ConvertTo-Json -Depth 4" },
  { name: "S14_read_big_log_raw", cmd: "Get-Content -LiteralPath 'big_log.log' -Raw" },
  { name: "S15_head_digest_rs", cmd: "Get-Content -LiteralPath 'digest.rs' -Head 80" },
];

const FASTSH_STEPS = [
  { name: "S01_list_files", cmd: "ls -la" },
  { name: "S02_count_lines", cmd: "wc -l *" },
  { name: "S03_grep_log_timeout", cmd: "rg -n E_TIMEOUT big_log.log" },
  { name: "S04_grep_fence_root", cmd: "rg -n 'check_path_within_root|blocked by --root' fence.rs" },
  { name: "S05_read_machine_facts", cmd: "cat machine_facts.json" },
  { name: "S06_headings_2026_12_10", cmd: "rg -n '^#{1,3} ' 2026-12-10.md" },
  { name: "S07_inspect_deep_verif_digest", cmd: "cat deep_verification_pass3.json" },
  { name: "S08_tail_big_log", cmd: "tail -n 30 big_log.log" },
  { name: "S09_grep_decide_security", cmd: "rg -n 'REQUIRE_SECURITY_ENV|POLICY_UNREADABLE' decide.ts" },
  { name: "S10_grep_search_zerohits", cmd: "rg -n 'zeroHits|STORED_SOURCES' search.ts" },
  { name: "S11_slice_fence_170_260", cmd: "slice fence.rs:170-260" },
  { name: "S12_read_plan_md", cmd: "cat 00_KE_HOACH_TRIEN_KHAI_PHIEU_1.md" },
  { name: "S13_extract_verified_shas", cmd: "jq '.commits[\"109cd1f\"], .commits[\"143b33c\"]' verified_evidence.json" },
  { name: "S14_digest_big_log", cmd: "cat big_log.log" },
  { name: "S15_head_digest_rs", cmd: "head -n 80 digest.rs" },
];

const CM_STEPS = [
  { name: "S01_list_files", tool: "ctx_execute", args: { language: "javascript", code: "const fs=require('fs'); for(const f of fs.readdirSync('.')) console.log(f, fs.statSync(f).size);" } },
  { name: "S02_count_lines", tool: "ctx_execute", args: { language: "javascript", code: "const fs=require('fs'); for(const f of fs.readdirSync('.')) console.log(f, fs.readFileSync(f,'utf8').split('\\n').length);" } },
  { name: "S03_grep_log_timeout", tool: "ctx_execute", args: { language: "javascript", code: "const fs=require('fs'); fs.readFileSync('big_log.log','utf8').split('\\n').forEach((l,i)=>{if(l.includes('E_TIMEOUT')) console.log((i+1)+':'+l);});" } },
  { name: "S04_grep_fence_root", tool: "ctx_execute", args: { language: "javascript", code: "const fs=require('fs'); fs.readFileSync('fence.rs','utf8').split('\\n').forEach((l,i)=>{if(/check_path_within_root|blocked by --root/.test(l)) console.log((i+1)+':'+l);});" } },
  { name: "S05_read_machine_facts", tool: "ctx_execute", args: { language: "javascript", code: "console.log(require('fs').readFileSync('machine_facts.json','utf8'));" } },
  { name: "S06_headings_2026_12_10", tool: "ctx_execute", args: { language: "javascript", code: "require('fs').readFileSync('2026-12-10.md','utf8').split('\\n').forEach((l,i)=>{if(/^#{1,3} /.test(l)) console.log((i+1)+':'+l);});" } },
  { name: "S07_index_deep_verif", tool: "ctx_index", args: { path: path.join(BENCH_REPO, "deep_verification_pass3.json"), source: "deep_verif_p3" } },
  { name: "S08_tail_big_log", tool: "ctx_execute", args: { language: "javascript", code: "const lines=require('fs').readFileSync('big_log.log','utf8').trimEnd().split('\\n'); console.log(lines.slice(-30).join('\\n'));" } },
  { name: "S09_grep_decide_security", tool: "ctx_execute", args: { language: "javascript", code: "require('fs').readFileSync('decide.ts','utf8').split('\\n').forEach((l,i)=>{if(/REQUIRE_SECURITY_ENV|POLICY_UNREADABLE/.test(l)) console.log((i+1)+':'+l);});" } },
  { name: "S10_grep_search_zerohits", tool: "ctx_execute", args: { language: "javascript", code: "require('fs').readFileSync('search.ts','utf8').split('\\n').forEach((l,i)=>{if(/zeroHits|STORED_SOURCES/.test(l)) console.log((i+1)+':'+l);});" } },
  { name: "S11_slice_fence_170_260", tool: "ctx_execute", args: { language: "javascript", code: "const lines=require('fs').readFileSync('fence.rs','utf8').split('\\n'); console.log(lines.slice(169,260).join('\\n'));" } },
  { name: "S12_read_plan_md", tool: "ctx_execute", args: { language: "javascript", code: "console.log(require('fs').readFileSync('00_KE_HOACH_TRIEN_KHAI_PHIEU_1.md','utf8'));" } },
  { name: "S13_extract_verified_shas", tool: "ctx_execute", args: { language: "javascript", code: "const j=JSON.parse(require('fs').readFileSync('verified_evidence.json','utf8')); console.log(JSON.stringify({fastsh:j.commits['109cd1f'],ctx:j.commits['143b33c']},null,2));" } },
  { name: "S14_search_deep_verif_fts5", tool: "ctx_search", args: { queries: ["head_commit 143b33c"], source: "deep_verif_p3" } },
  { name: "S15_head_digest_rs", tool: "ctx_execute", args: { language: "javascript", code: "const lines=require('fs').readFileSync('digest.rs','utf8').split('\\n'); console.log(lines.slice(0,80).join('\\n'));" } },
];

function runPowerShellBaseline() {
  const steps = [];
  const tStart = performance.now();
  for (const s of PS_STEPS) {
    const t0 = performance.now();
    const res = spawnSync(
      "powershell.exe",
      ["-NoProfile", "-NonInteractive", "-Command", s.cmd],
      { cwd: BENCH_REPO, encoding: "utf8", maxBuffer: 16 * 1024 * 1024 }
    );
    const ms = Math.round((performance.now() - t0) * 100) / 100;
    const out = (res.stdout || "") + (res.stderr || "");
    steps.push({
      name: s.name,
      exitCode: res.status,
      ms,
      bytes: Buffer.byteLength(out, "utf8"),
    });
  }
  const totalMs = Math.round((performance.now() - tStart) * 100) / 100;
  const totalBytes = steps.reduce((a, b) => a + b.bytes, 0);
  return { totalMs, totalBytes, steps };
}

async function runFastshSeq(client) {
  const steps = [];
  const tStart = performance.now();
  for (const s of FASTSH_STEPS) {
    const r = await client.callTool("run", { cmd: s.cmd });
    steps.push({ name: s.name, isError: r.isError, ms: r.ms, bytes: r.bytes });
  }
  const totalMs = Math.round((performance.now() - tStart) * 100) / 100;
  const totalBytes = steps.reduce((a, b) => a + b.bytes, 0);
  return { totalMs, totalBytes, steps };
}

async function runFastshBatch(client) {
  const t0 = performance.now();
  const b1 = await client.callTool("run_batch", {
    cmds: FASTSH_STEPS.slice(0, 10).map((s) => s.cmd),
  });
  const b2 = await client.callTool("run_batch", {
    cmds: FASTSH_STEPS.slice(10, 15).map((s) => s.cmd),
  });
  const totalMs = Math.round((performance.now() - t0) * 100) / 100;
  return {
    totalMs,
    totalBytes: b1.bytes + b2.bytes,
    batches: [
      { batch: 1, cmds: 10, ms: b1.ms, bytes: b1.bytes, isError: b1.isError },
      { batch: 2, cmds: 5, ms: b2.ms, bytes: b2.bytes, isError: b2.isError },
    ],
  };
}

async function runContextModeSeq(client) {
  const steps = [];
  const tStart = performance.now();
  for (const s of CM_STEPS) {
    const r = await client.callTool(s.tool, s.args);
    steps.push({ name: s.name, tool: s.tool, isError: r.isError, ms: r.ms, bytes: r.bytes });
  }
  const totalMs = Math.round((performance.now() - tStart) * 100) / 100;
  const totalBytes = steps.reduce((a, b) => a + b.bytes, 0);
  return { totalMs, totalBytes, steps };
}

async function main() {
  console.error("Running Config A: PowerShell 5.1 Baseline...");
  const baseline = runPowerShellBaseline();

  console.error("Running Config B: fastsh MCP (Cold, Warm, Batch)...");
  const fastshClient = new McpClient(FASTSH_EXE, ["mcp", "--root", BENCH_REPO], BENCH_REPO);
  const tInitF0 = performance.now();
  await fastshClient.start();
  const fastshInitMs = Math.round((performance.now() - tInitF0) * 100) / 100;
  const fastshCold = await runFastshSeq(fastshClient);
  const fastshWarm = await runFastshSeq(fastshClient);
  const fastshBatch = await runFastshBatch(fastshClient);
  await fastshClient.close();

  console.error("Running Config C: context-mode MCP...");
  const cmClient = new McpClient(process.execPath, [CM_SERVER, "--agent", "claude-code"], BENCH_REPO, {
    HOME: FAKE_HOME,
    USERPROFILE: FAKE_HOME,
    CONTEXT_MODE_DATA_DIR: CM_DATA,
  });
  const tInitC0 = performance.now();
  await cmClient.start();
  const cmInitMs = Math.round((performance.now() - tInitC0) * 100) / 100;
  const cmSeq = await runContextModeSeq(cmClient);
  await cmClient.close();

  const summary = {
    executed_at_utc: new Date().toISOString(),
    corpus_dir: BENCH_REPO,
    step_count: 15,
    baseline_powershell: {
      total_ms: baseline.totalMs,
      total_bytes: baseline.totalBytes,
    },
    fastsh_seq_cold: {
      mcp_init_ms: fastshInitMs,
      total_ms: fastshCold.totalMs,
      total_bytes: fastshCold.totalBytes,
      speedup_vs_baseline: Number((baseline.totalMs / fastshCold.totalMs).toFixed(2)),
      byte_reduction_pct: Number(((1 - fastshCold.totalBytes / baseline.totalBytes) * 100).toFixed(2)),
    },
    fastsh_seq_warm: {
      total_ms: fastshWarm.totalMs,
      total_bytes: fastshWarm.totalBytes,
      speedup_vs_baseline: Number((baseline.totalMs / fastshWarm.totalMs).toFixed(2)),
      byte_reduction_pct: Number(((1 - fastshWarm.totalBytes / baseline.totalBytes) * 100).toFixed(2)),
    },
    fastsh_batch_2calls: {
      total_ms: fastshBatch.totalMs,
      total_bytes: fastshBatch.totalBytes,
      speedup_vs_baseline: Number((baseline.totalMs / fastshBatch.totalMs).toFixed(2)),
      byte_reduction_pct: Number(((1 - fastshBatch.totalBytes / baseline.totalBytes) * 100).toFixed(2)),
    },
    context_mode_seq: {
      mcp_init_ms: cmInitMs,
      total_ms: cmSeq.totalMs,
      total_bytes: cmSeq.totalBytes,
      speedup_vs_baseline: Number((baseline.totalMs / cmSeq.totalMs).toFixed(2)),
      byte_reduction_pct: Number(((1 - cmSeq.totalBytes / baseline.totalBytes) * 100).toFixed(2)),
    },
    details: {
      baseline,
      fastshCold,
      fastshWarm,
      fastshBatch,
      cmSeq,
    },
  };

  writeFileSync(RESULTS_PATH, JSON.stringify(summary, null, 2), "utf8");
  console.log(JSON.stringify({
    baseline_powershell: summary.baseline_powershell,
    fastsh_seq_cold: summary.fastsh_seq_cold,
    fastsh_seq_warm: summary.fastsh_seq_warm,
    fastsh_batch_2calls: summary.fastsh_batch_2calls,
    context_mode_seq: summary.context_mode_seq,
  }, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
