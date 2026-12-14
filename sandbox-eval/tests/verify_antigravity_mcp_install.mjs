import { spawn } from "node:child_process";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";

const WORKSPACE = "d:\\ANTIGRAVITY\\ha-tang-antigravity";
const MCP_CFG = path.join(os.homedir(), ".gemini", "config", "mcp_config.json");
const OUT_PATH = path.join(WORKSPACE, "sandbox-eval", "results", "antigravity_install_verify.json");

class McpClient {
  constructor(cfg, cwd) {
    this.cfg = cfg;
    this.cwd = cwd;
    this.nextId = 1;
    this.pending = new Map();
    this.buf = "";
    this.stderr = [];
    this.proc = null;
  }
  async start() {
    this.proc = spawn(this.cfg.command, this.cfg.args || [], {
      cwd: this.cwd,
      env: { ...process.env, ...(this.cfg.env || {}) },
      stdio: ["pipe", "pipe", "pipe"],
    });
    this.proc.stdout.setEncoding("utf8");
    this.proc.stderr.setEncoding("utf8");
    this.proc.stderr.on("data", (d) => this.stderr.push(d));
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
    const init = await this.request("initialize", {
      protocolVersion: "2024-11-05",
      capabilities: {},
      clientInfo: { name: "antigravity-mcp-verify", version: "1.0.0" },
    });
    this.notify("notifications/initialized", {});
    return init;
  }
  request(method, params, timeoutMs = 15000) {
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
    return { isError: Boolean(res.isError), ms, bytes: Buffer.byteLength(text, "utf8"), text };
  }
  async close() {
    if (!this.proc) return;
    try { this.proc.stdin.end(); } catch {}
    await new Promise((resolve) => {
      const t = setTimeout(() => { try { this.proc.kill("SIGKILL"); } catch {} resolve(); }, 1500);
      this.proc.once("exit", () => { clearTimeout(t); resolve(); });
    });
  }
}

function listFiles(dir) {
  if (!existsSync(dir)) return [];
  const out = [];
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...listFiles(p));
    else out.push(p);
  }
  return out;
}

async function main() {
  const cfg = JSON.parse(readFileSync(MCP_CFG, "utf8"));
  const fastshCfg = cfg.mcpServers.fastsh;
  const cmCfg = cfg.mcpServers["context-mode"];

  // 1. Verify fastsh from mcp_config.json
  const fc = new McpClient(fastshCfg, WORKSPACE);
  const fInit = await fc.start();
  const fTools = await fc.request("tools/list", {});
  const fPwdDefault = await fc.callTool("run", { cmd: "pwd" });
  const fReadWithCwd = await fc.callTool("run", {
    cmd: "cat 00_KE_HOACH_TRIEN_KHAI_PHIEU_1.md | head -n 3",
    cwd: WORKSPACE,
  });
  const fBlocked = await fc.callTool("run", { cmd: "cat C:/Windows/System32/drivers/etc/hosts" });
  await fc.close();

  // 2. Verify context-mode from mcp_config.json
  const cc = new McpClient(cmCfg, WORKSPACE);
  const cInit = await cc.start();
  const cTools = await cc.request("tools/list", {});
  const cIndex = await cc.callTool("ctx_index", {
    path: path.join(WORKSPACE, "00_KE_HOACH_TRIEN_KHAI_PHIEU_1.md"),
    source: "phieu1_verify",
  });
  const cSearch = await cc.callTool("ctx_search", {
    queries: ["Elastic-2.0 fastsh"],
    source: "phieu1_verify",
  });
  await cc.close();

  const dataFiles = listFiles("D:\\ANTIGRAVITY\\_infra\\context-mode-data");
  const result = {
    verified_at_utc: new Date().toISOString(),
    mcp_config_path: MCP_CFG,
    mcp_server_keys: Object.keys(cfg.mcpServers),
    fastsh: {
      serverInfo: fInit.serverInfo,
      tools: (fTools.tools || []).map((t) => t.name),
      default_pwd: fPwdDefault.text.trim(),
      read_inside_root_ok: !fReadWithCwd.isError && fReadWithCwd.text.includes("Phiếu 1"),
      read_inside_preview: fReadWithCwd.text.slice(0, 200),
      blocked_outside_root_ok: fBlocked.isError && fBlocked.text.includes("blocked by --root"),
      blocked_preview: fBlocked.text,
    },
    context_mode: {
      serverInfo: cInit.serverInfo,
      tools: (cTools.tools || []).map((t) => t.name),
      ctx_index_ok: !cIndex.isError && cIndex.text.includes("Indexed"),
      ctx_index_reply: cIndex.text,
      ctx_search_ok: !cSearch.isError && cSearch.text.includes("fastsh"),
      ctx_search_bytes: cSearch.bytes,
      db_created_in_infra: dataFiles.some((f) => f.endsWith(".db")),
      data_files: dataFiles,
    },
  };

  writeFileSync(OUT_PATH, JSON.stringify(result, null, 2), "utf8");
  console.log(JSON.stringify(result, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
