// (0.8.1) VanaSync stopped working after the 0.8.0 update (J's Post-Patch Recovery handoff, 2026-12-05): app.js ran the
// new album code during start-up, before the settings were read, and threw. The module stopped there, so no button was
// ever wired, nothing played and Game Sync never connected. These checks keep start-up order safe.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { offerNewAlbums, settings } from "../app/core.js";

const app = readFileSync(new URL("../app/app.js", import.meta.url), "utf8");

test("offerNewAlbums never throws before the settings exist", () => {
  const library = { sets: [{ id: "A001", group: "album" }], tracks: { a: { set: "A001", group: "album" } } };
  assert.equal(offerNewAlbums(undefined, library), false);
  assert.equal(offerNewAlbums(null, library), false);
  assert.equal(offerNewAlbums({}, library), false);
  assert.doesNotThrow(() => offerNewAlbums(settings({}), undefined));
});

test("start-up: top-level state used by loadLibrary() is declared before the first call", () => {
  const firstCall = app.indexOf("await loadLibrary();");
  assert.ok(firstCall > 0);
  for (const name of ["releaseTimer", "library", "prefs"]) {
    const decl = app.search(new RegExp(`^let ${name}\\b`, "m"));
    assert.ok(decl >= 0 && decl < firstCall, `${name} must be declared before start-up calls loadLibrary()`);
  }
});

test("start-up: the album offer inside loadLibrary() is guarded, and made once the settings are read", () => {
  const body = app.slice(app.indexOf("async function loadLibrary()"), app.indexOf("function releaseNoticeSoon()"));
  assert.match(body, /if \(prefs && offerNewAlbums\(prefs, library\)\)/);
  const read = app.indexOf('log("Stored settings could not be read");');
  assert.ok(app.indexOf("offerNewAlbums(prefs, library)", read) > read, "offer made after the settings are read");
});
