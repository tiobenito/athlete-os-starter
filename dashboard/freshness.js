/* Prevent a dashboard opened after a missed run from labeling yesterday's
   plan/readiness as today's. Sample fixtures never become real data. */
(function (global) {
  "use strict";
  function localDay(date, timezone) {
    var parts = new Intl.DateTimeFormat("en-CA", {timeZone: timezone,
      year: "numeric", month: "2-digit", day: "2-digit"}).formatToParts(date);
    var field = function (key) { return parts.find(function (p) { return p.type === key; }).value; };
    return field("year") + "-" + field("month") + "-" + field("day");
  }
  function fresh(data, now) {
    try {
      var clock = now || new Date(), generated = new Date(data.generated_at), timezone = data.athlete.timezone;
      return !!timezone && !isNaN(generated.getTime()) &&
        generated.getTime() <= clock.getTime() + 300000 &&
        localDay(generated, timezone) === localDay(clock, timezone);
    } catch (_) { return false; }
  }
  function guard(data, now) {
    if (fresh(data, now)) return data;
    var safe = JSON.parse(JSON.stringify(data));
    safe.readiness = { verdict:"CAUTION", score:null,
      reason:"No current athlete-local snapshot. Refresh before reviewing a workout.",
      sources:{whoop_recovery:null, oura_readiness:null, garmin_readiness:null, sleep_hours:null, hrv_ms:null, resting_hr:null} };
    safe.today = { title:null, type:"rest", duration_min:null, distance_km:null, intensity:null, structure:[],
      purpose:null, rationale:"Stale snapshot: no current workout draft.", pushed_to_watch:false };
    safe.load = {acute_7d:null, chronic_28d:null, ratio:null, band:null, trend:null};
    if (safe.status && safe.status.connectors) {
      Object.keys(safe.status.connectors).forEach(function (k) {
        if (safe.status.connectors[k] !== "not_configured") safe.status.connectors[k] = "stale";
      });
      safe.status.last_error = "Stored snapshot is not current; historical charts are not today's data.";
    }
    return safe;
  }
  var timer;
  function watch(data, onStale) {
    if (timer) { clearInterval(timer); timer = null; }
    if (fresh(data)) {
      timer = setInterval(function () {
        if (!fresh(data)) { clearInterval(timer); timer = null; onStale(); }
      }, 60000);
    }
  }
  var api = {fresh: fresh, guard: guard, watch: watch};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else global.AthleteFreshness = api;
})(typeof window !== "undefined" ? window : globalThis);
