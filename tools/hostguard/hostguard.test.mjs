import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, test } from "node:test";
import {
  WATCH_MODES,
  compareSnapshots,
  defaultAntigravityManifest,
  digestEntry,
  parseScServiceOutput,
  probeWindowsServices,
  takeSnapshot,
} from "./hostguard.mjs";

const tempDirs = [];
function makeTempDir(prefix = "hg-test-") {
  const dir = mkdtempSync(path.join(os.tmpdir(), prefix));
  tempDirs.push(dir);
  return dir;
}

afterEach(() => {
  while (tempDirs.length > 0) {
    rmSync(tempDirs.pop(), { recursive: true, force: true });
  }
});

const HOSTGUARD_CLI = path.resolve(import.meta.dirname, "hostguard.mjs");

describe("Hostguard 3-mode integrity watcher", () => {
  test("watchFull detects 1-byte edit, creation, dir-collision, and never leaks file contents", () => {
    const root = makeTempDir("hg-việt & space-");
    const cfg = path.join(root, "mcp_config.json");
    const secretVal = "SUPER_SECRET_TOKEN_DO_NOT_SERIALIZE_9911";
    writeFileSync(cfg, JSON.stringify({ apiKey: secretVal }), "utf8");

    const missingCfg = path.join(root, "hooks.json");
    const dirCollision = path.join(root, "should_be_file.json");
    mkdirSync(dirCollision);

    const manifest = {
      scope: "test",
      entries: [
        { path: cfg, mode: WATCH_MODES.FULL },
        { path: missingCfg, mode: WATCH_MODES.FULL },
        { path: dirCollision, mode: WATCH_MODES.FULL },
      ],
    };

    const before = takeSnapshot(manifest);
    assert.match(before.paths[cfg], /^sha256:[a-f0-9]{64}$/);
    assert.equal(before.paths[missingCfg], "absent");
    assert.equal(before.paths[dirCollision], "unexpected-dir");
    assert.equal(JSON.stringify(before).includes(secretVal), false);

    // Unchanged check
    const same = takeSnapshot(manifest);
    const diffClean = compareSnapshots(before, same);
    assert.equal(diffClean.allUnchanged, true);
    assert.equal(diffClean.changed.length, 0);

    // Modify 1 byte
    writeFileSync(cfg, JSON.stringify({ apiKey: "SUPER_SECRET_TOKEN_DO_NOT_SERIALIZE_9912" }), "utf8");
    const afterEdit = takeSnapshot(manifest);
    const diffEdit = compareSnapshots(before, afterEdit);
    assert.equal(diffEdit.allUnchanged, false);
    assert.equal(diffEdit.changed.length, 1);
    assert.equal(diffEdit.changed[0].path, cfg);
  });

  test("watchExistence ignores log/subdir growth while detecting creation or deletion", () => {
    const root = makeTempDir();
    const brainDir = path.join(root, "brain");
    const absentDir = path.join(root, "future-dir");
    mkdirSync(brainDir);
    const logFile = path.join(brainDir, "session.log");
    writeFileSync(logFile, "line1\n", "utf8");

    const manifest = {
      entries: [
        { path: brainDir, mode: WATCH_MODES.EXISTENCE },
        { path: absentDir, mode: WATCH_MODES.EXISTENCE },
      ],
    };

    const before = takeSnapshot(manifest);
    assert.match(before.paths[brainDir], /^present:type=dir;mode=/);
    assert.equal(before.paths[absentDir], "absent");

    // Append heavy data & create nested files -> must remain unchanged
    writeFileSync(logFile, "line1\n" + "x".repeat(8192), "utf8");
    writeFileSync(path.join(brainDir, "extra.txt"), "new file", "utf8");
    const afterGrowth = takeSnapshot(manifest);
    const diffGrowth = compareSnapshots(before, afterGrowth);
    assert.equal(diffGrowth.allUnchanged, true);

    // Creating absentDir must trigger drift
    mkdirSync(absentDir);
    const afterCreate = takeSnapshot(manifest);
    const diffCreate = compareSnapshots(before, afterCreate);
    assert.equal(diffCreate.allUnchanged, false);
    assert.equal(diffCreate.changed[0].path, absentDir);
    assert.match(diffCreate.changed[0].summary, /^absent -> present:type=dir/);
  });

  test("watchBeaconEntries / watchEntries ignores unrelated files and size changes, detects matching entries", () => {
    const root = makeTempDir();
    const svcDir = path.join(root, "services");
    const pluginsDir = path.join(root, "plugins");
    mkdirSync(svcDir);
    mkdirSync(pluginsDir);

    writeFileSync(path.join(svcDir, "beacon-agent.json"), "a", "utf8");
    writeFileSync(path.join(svcDir, "other-app.json"), "b", "utf8");

    const manifest = {
      entries: [
        { path: svcDir, mode: WATCH_MODES.BEACON_ENTRIES },
        { path: pluginsDir, mode: WATCH_MODES.ENTRIES, keywords: ["*"] },
      ],
    };

    const before = takeSnapshot(manifest);
    assert.equal(before.paths[svcDir], "entries:beacon-agent.json");
    assert.equal(before.paths[pluginsDir], "entries:");

    // Unrelated file + size change on matching file -> unchanged
    writeFileSync(path.join(svcDir, "unrelated-2.json"), "z", "utf8");
    writeFileSync(path.join(svcDir, "beacon-agent.json"), "a".repeat(2048), "utf8");
    const afterNoise = takeSnapshot(manifest);
    assert.equal(compareSnapshots(before, afterNoise).allUnchanged, true);

    // New matching entry and new plugin dir -> drift
    writeFileSync(path.join(svcDir, "My-Beacon-Helper.plist"), "x", "utf8");
    mkdirSync(path.join(pluginsDir, "autocad-vn"));
    const afterNew = takeSnapshot(manifest);
    const diff = compareSnapshots(before, afterNew);
    assert.equal(diff.allUnchanged, false);
    assert.equal(diff.changed.length, 2);
    assert.equal(afterNew.paths[svcDir], "entries:My-Beacon-Helper.plist,beacon-agent.json");
    assert.equal(afterNew.paths[pluginsDir], "entries:autocad-vn");
  });

  test("servicesAvailable=false yields inconclusive instead of false drift", () => {
    const before = {
      paths: { "a.json": "sha256:1111" },
      servicesAvailable: false,
      services: null,
    };
    const after = {
      paths: { "a.json": "sha256:1111" },
      servicesAvailable: true,
      services: ["BeaconCollector"],
    };

    const diff1 = compareSnapshots(before, after);
    assert.equal(diff1.allUnchanged, true);
    assert.equal(diff1.servicesComparison, "inconclusive");
    assert.equal(diff1.servicesVerified, false);
    assert.equal(diff1.statusDescription, "files_unchanged_services_unverified");

    const diff2 = compareSnapshots(
      { paths: {}, servicesAvailable: true, services: ["BeaconA"] },
      { paths: {}, servicesAvailable: true, services: ["BeaconA", "BeaconB"] }
    );
    assert.equal(diff2.allUnchanged, false);
    assert.equal(diff2.servicesComparison, "changed");
    assert.deepEqual(diff2.newServices, ["BeaconB"]);
    assert.equal(diff2.statusDescription, "drift_detected");
  });

  test("parseScServiceOutput and probeWindowsServices handle mock output and failure cleanly", () => {
    const sampleSc = [
      "SERVICE_NAME: wuauserv",
      "DISPLAY_NAME: Windows Update",
      "",
      "SERVICE_NAME: BeaconEndpoint",
      "DISPLAY_NAME: Asymptote Beacon Collector",
      "",
      "SERVICE_NAME: CustomAgentSvc",
      "DISPLAY_NAME: Antigravity Helper Service",
    ].join("\r\n");

    const parsed = parseScServiceOutput(sampleSc, ["beacon", "antigravity"]);
    assert.deepEqual(parsed, ["BeaconEndpoint", "CustomAgentSvc"]);

    const failProbe = probeWindowsServices({
      platform: "win32",
      runner: () => ({ error: new Error("blocked"), status: null }),
    });
    assert.equal(failProbe.available, false);
    assert.equal(failProbe.services, null);
  });

  test("defaultAntigravityManifest only targets Antigravity paths and never touches .claude", () => {
    const m = defaultAntigravityManifest({ USERPROFILE: "C:\\Users\\TestUser" });
    const paths = m.entries.map((e) => e.path.replaceAll("\\", "/").toLowerCase());
    assert.ok(paths.some((p) => p.includes("/.gemini/config/mcp_config.json")));
    assert.ok(paths.some((p) => p.includes("antigravity-nghien-cuu/.agents/hooks.json")));
    assert.equal(paths.some((p) => p.includes("/.claude/")), false);
  });

  test("CLI snapshot/compare/verify exit codes: 0 clean, 1 drift, 2 bad args", () => {
    const root = makeTempDir();
    const targetFile = path.join(root, "cfg.json");
    writeFileSync(targetFile, '{"ok":true}', "utf8");
    const manifestFile = path.join(root, "manifest.json");
    writeFileSync(
      manifestFile,
      JSON.stringify({ entries: [{ path: targetFile, mode: WATCH_MODES.FULL }] }),
      "utf8"
    );
    const snapBefore = path.join(root, "before.json");
    const snapAfter = path.join(root, "after.json");

    const r1 = spawnSync(process.execPath, [HOSTGUARD_CLI, "snapshot", "--out", snapBefore, "--manifest", manifestFile, "--json"], { encoding: "utf8" });
    assert.equal(r1.status, 0);

    const rVerifyClean = spawnSync(process.execPath, [HOSTGUARD_CLI, "verify", "--baseline", snapBefore, "--json"], { encoding: "utf8" });
    assert.equal(rVerifyClean.status, 0);
    assert.equal(JSON.parse(rVerifyClean.stdout).allUnchanged, true);

    // Mutate file -> verify must exit 1
    writeFileSync(targetFile, '{"ok":false}', "utf8");
    const r2 = spawnSync(process.execPath, [HOSTGUARD_CLI, "snapshot", "--out", snapAfter, "--manifest", manifestFile], { encoding: "utf8" });
    assert.equal(r2.status, 0);

    const rCompareDrift = spawnSync(process.execPath, [HOSTGUARD_CLI, "compare", "--before", snapBefore, "--after", snapAfter, "--json"], { encoding: "utf8" });
    assert.equal(rCompareDrift.status, 1);
    assert.equal(JSON.parse(rCompareDrift.stdout).allUnchanged, false);

    const rBad = spawnSync(process.execPath, [HOSTGUARD_CLI, "compare", "--before", snapBefore], { encoding: "utf8" });
    assert.equal(rBad.status, 2);

    // Ensure snapshot file contains digest, not secret raw content
    const snapRaw = readFileSync(snapBefore, "utf8");
    assert.equal(snapRaw.includes('{"ok":true}'), false);
  });
});
