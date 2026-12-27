const assert = require("node:assert/strict");
const test = require("node:test");
const {guard, fresh} = require("../dashboard/freshness.js");
const fixture = {
  athlete:{timezone:"America/Mazatlan"}, generated_at:"2026-12-26T18:00:00-07:00",
  today:{title:"Synthetic draft", pushed_to_watch:true},
  readiness:{verdict:"GO",score:98}, status:{connectors:{oura:"ok",whoop:"not_configured"}}
};
test("athlete-local date not UTC day", () => {
  const same = new Date("2026-12-27T03:00:00Z");
  assert.equal(fresh(fixture,same), true);
  assert.equal(guard(fixture,same).today.title,"Synthetic draft");
});
test("stale snapshot never shows current plan or recovery", () => {
  const stale = guard(fixture,new Date("2026-12-27T08:00:00Z"));
  assert.equal(stale.today.title,null);
  assert.equal(stale.today.pushed_to_watch,false);
  assert.equal(stale.readiness.score,null);
  assert.notEqual(stale.readiness.verdict,"GO");
  assert.equal(stale.status.connectors.oura,"stale");
  assert.equal(stale.status.connectors.whoop,"not_configured");
});
test("legacy unzoned snapshots are unavailable, not current", () => {
  assert.equal(fresh({...fixture,athlete:{}},new Date("2026-12-27T03:00:00Z")),false);
});
