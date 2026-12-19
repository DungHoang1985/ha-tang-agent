import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, test } from "node:test";
import { countNormalizedLines, validateProject } from "./check.mjs";

const tempDirs = [];
function makeTempDir(prefix = "hygiene-test-") {
  const dir = mkdtempSync(path.join(os.tmpdir(), prefix));
  tempDirs.push(dir);
  return dir;
}

afterEach(() => {
  while (tempDirs.length > 0) {
    rmSync(tempDirs.pop(), { recursive: true, force: true });
  }
});

const CHECK_CLI = path.resolve(import.meta.dirname, "check.mjs");

function makeLines(count, eol = "\n", trailing = true) {
  const lines = Array.from({ length: count }, (_, i) => `Rule line ${i + 1}`);
  return lines.join(eol) + (trailing ? eol : "");
}

function validHandoffMarkdown() {
  return [
    "# Bàn giao Phiên — Demo Antigravity",
    "",
    "## 1. Bối cảnh & Trạng thái Hiện tại",
    "- Đã hoàn tất dựng Hostguard và Stop gate.",
    "",
    "## 2. Bằng chứng & Đường dẫn/SHA đã kiểm chứng",
    "- tools/hostguard/hostguard.mjs (7/7 PASS).",
    "",
    "## 3. Quyết định đã chốt / Loại bỏ",
    "- Loại bỏ fastsh và context-mode.",
    "",
    "## 4. Ràng buộc bất biến",
    "- Không sửa ~/.gemini/config khi chưa duyệt.",
    "",
    "## 5. Bước kế tiếp & Rủi ro còn mở",
    "- Chạy verify định kỳ trước khi tích hợp.",
    "",
  ].join("\n");
}

describe("Project Hygiene Static Checker (Pha 4)", () => {
  test("locks AGENTS.md / CLAUDE.md / GEMINI.md at <= 130 lines (LF/CRLF, trailing newline) and <= 24000 bytes", () => {
    const root = makeTempDir();
    const agentsPath = path.join(root, "AGENTS.md");
    const claudePath = path.join(root, "CLAUDE.md");
    const geminiPath = path.join(root, "GEMINI.md");

    // Exactly 130 lines with LF + trailing newline and CRLF without trailing newline -> PASS
    writeFileSync(agentsPath, makeLines(130, "\n", true), "utf8");
    writeFileSync(claudePath, makeLines(130, "\r\n", false), "utf8");
    assert.equal(countNormalizedLines(makeLines(130, "\n", true)), 999);
    assert.equal(validateProject(root).ok, true);

    // 131 lines -> FAIL
    writeFileSync(agentsPath, makeLines(131, "\n", true), "utf8");
    const r131 = validateProject(root);
    assert.equal(r131.ok, false);
    assert.ok(r131.errors.some((e) => e.includes("AGENTS.md") && e.includes("131 lines")));

    // CLAUDE.md & GEMINI.md > 130 lines -> FAIL
    writeFileSync(agentsPath, makeLines(10, "\n", true), "utf8");
    writeFileSync(claudePath, makeLines(131, "\n", false), "utf8");
    writeFileSync(geminiPath, makeLines(135, "\n", true), "utf8");
    const rBoth = validateProject(root);
    assert.equal(rBoth.ok, false);
    assert.ok(rBoth.errors.some((e) => e.includes("CLAUDE.md")));
    assert.ok(rBoth.errors.some((e) => e.includes("GEMINI.md")));

    // <= 130 lines but > 24000 bytes -> FAIL
    writeFileSync(claudePath, "ok\n", "utf8");
    writeFileSync(geminiPath, "ok\n", "utf8");
    writeFileSync(agentsPath, "A".repeat(25_000) + "\n", "utf8");
    const rBytes = validateProject(root);
    assert.equal(rBytes.ok, false);
    assert.ok(rBytes.errors.some((e) => e.includes("24000")));
  });

  test("catches unresolved placeholders outside templates/ while allowing templates/", () => {
    const root = makeTempDir();
    mkdirSync(path.join(root, "templates"), { recursive: true });
    // Build marker strings dynamically so check.mjs --root . does not flag this test file itself
    const ph1 = "{{" + "PROJECT_NAME" + "}}";
    const ph2 = "TO" + "DO(fix)";
    const ph3 = "FIX" + "ME";
    const ph4 = "<TB" + "D>";
    const ph5 = "[FILL_" + "IN]";

    writeFileSync(path.join(root, "templates", "sample.md"), `${ph1} ${ph2} ${ph3}\n`, "utf8");
    writeFileSync(path.join(root, "CUSTOM_TEMPLATE.md"), `${ph1}\n`, "utf8");
    assert.equal(validateProject(root).ok, true);

    for (const marker of [ph1, ph2, ph3, ph4, ph5]) {
      const f = path.join(root, "README.md");
      writeFileSync(f, `Hello ${marker}\n`, "utf8");
      const r = validateProject(root);
      assert.equal(r.ok, false, `Expected marker ${marker} to fail`);
    }
  });

  test("validates JSON and Antigravity hooks.json schema including coexistence with anti-fabrication-core-gate", () => {
    const root = makeTempDir();
    mkdirSync(path.join(root, ".agents"), { recursive: true });

    const validHooks = {
      "anti-fabrication-core-gate": {
        enabled: true,
        Stop: [{ type: "command", command: "C:\\Python314\\python.exe gate.py --hook-stop", timeout: 15 }],
      },
      "continual-learning-4gate": {
        enabled: true,
        Stop: [{ type: "command", command: 'node "./tools/continual-learning/stop-gate.mjs"', timeout: 10 }],
      },
    };
    writeFileSync(path.join(root, ".agents", "hooks.json"), JSON.stringify(validHooks, null, 2), "utf8");
    assert.equal(validateProject(root).ok, true);

    // Invalid event name "OnExit"
    writeFileSync(
      path.join(root, ".agents", "hooks.json"),
      JSON.stringify({ bad: { OnExit: [{ command: "echo hi" }] } }),
      "utf8"
    );
    const rBadEvent = validateProject(root);
    assert.equal(rBadEvent.ok, false);
    assert.ok(rBadEvent.errors.some((e) => e.includes('unsupported event/field "OnExit"')));

    // Missing command string
    writeFileSync(
      path.join(root, ".agents", "hooks.json"),
      JSON.stringify({ bad: { Stop: [{ type: "command" }] } }),
      "utf8"
    );
    const rMissingCmd = validateProject(root);
    assert.equal(rMissingCmd.ok, false);

    // Malformed JSON
    writeFileSync(path.join(root, "broken.json"), "{bad", "utf8");
    assert.equal(validateProject(root).ok, false);
  });

  test("blocks sensitive local files (.env, .key, .pem, settings.local.json) and denylist terms while allowing .env.example", () => {
    const root = makeTempDir();
    writeFileSync(path.join(root, ".env.example"), "API_KEY=example\n", "utf8");
    assert.equal(validateProject(root).ok, true);

    for (const badName of [".env", "secret.key", "cert.pem", "settings.local.json"]) {
      const r = makeTempDir();
      writeFileSync(path.join(r, badName), "sensitive\n", "utf8");
      const res = validateProject(r);
      assert.equal(res.ok, false, `Expected ${badName} to fail`);
    }

    const denyDir = makeTempDir();
    writeFileSync(path.join(denyDir, "notes.md"), "Client name: ACME_CONFIDENTIAL_99\n", "utf8");
    const resDeny = validateProject(denyDir, { denylist: ["ACME_CONFIDENTIAL_99"] });
    assert.equal(resDeny.ok, false);
    assert.ok(resDeny.errors.some((e) => e.includes("denylist")));
  });

  test("validates session handoff document sections and rejects missing sections or placeholders", () => {
    const root = makeTempDir();
    const handoffFile = path.join(root, "HANDOFF.md");
    writeFileSync(handoffFile, validHandoffMarkdown(), "utf8");
    assert.equal(validateProject(root).ok, true);

    // Missing section 5
    const incomplete = validHandoffMarkdown().replace("## 5. Bước kế tiếp & Rủi ro còn mở", "## 5. Ghi chú khác");
    writeFileSync(handoffFile, incomplete, "utf8");
    const resMissing = validateProject(root);
    assert.equal(resMissing.ok, false);
    assert.ok(resMissing.errors.some((e) => e.includes("Bước kế tiếp & Rủi ro")));

    // Template file itself must pass --check-handoff failure check if checked as real handoff
    const templatePath = path.resolve(import.meta.dirname, "..", "..", "templates", "SESSION_HANDOFF_TEMPLATE.md");
    const rTemplateCheck = validateProject(root, { checkHandoff: templatePath });
    assert.equal(rTemplateCheck.ok, false);
  });

  test("enforces full 40-char commit SHA pinning in GitHub Actions workflows", () => {
    const root = makeTempDir();
    const wfDir = path.join(root, ".github", "workflows");
    mkdirSync(wfDir, { recursive: true });

    const wfPath = path.join(wfDir, "ci.yml");
    writeFileSync(wfPath, "jobs:\n  test:\n    steps:\n      - uses: actions/checkout@v4\n", "utf8");
    assert.equal(validateProject(root).ok, false);

    writeFileSync(
      wfPath,
      "jobs:\n  test:\n    steps:\n      - uses: actions/checkout@11423005f850e4ba390f223ccb70e98c67f9a22f\n",
      "utf8"
    );
    assert.equal(validateProject(root).ok, true);
  });

  test("CLI returns exit 0 on clean tree, exit 1 on violation, exit 2 on invalid args", () => {
    const root = makeTempDir();
    writeFileSync(path.join(root, "AGENTS.md"), makeLines(20), "utf8");

    const okRes = spawnSync(process.execPath, [CHECK_CLI, "--root", root, "--json"], { encoding: "utf8" });
    assert.equal(okRes.status, 0);
    assert.equal(JSON.parse(okRes.stdout).ok, true);

    writeFileSync(path.join(root, "AGENTS.md"), makeLines(131), "utf8");
    const failRes = spawnSync(process.execPath, [CHECK_CLI, "--root", root, "--json"], { encoding: "utf8" });
    assert.equal(failRes.status, 1);
    assert.equal(JSON.parse(failRes.stdout).ok, false);

    const badArg = spawnSync(process.execPath, [CHECK_CLI, "--bogus-flag"], { encoding: "utf8" });
    assert.equal(badArg.status, 2);
  });
});
