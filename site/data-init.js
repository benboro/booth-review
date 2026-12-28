// Starts the college football data download while the page's scripts are still loading; app.js
// takes the response from window.siteDataEarly. A link that opens on another enabled sport
// skips it (same rule as resolveSport in sports/registry.js), so it never pays for this file.
(function () {
  function meta(name) {
    var m = document.querySelector('meta[name="' + name + '"]');
    return m ? m.content : '';
  }
  var sport = new URLSearchParams(location.search).get('sport');
  if (sport && sport !== 'cfb' && meta('booth-review-sports').split(',').indexOf(sport) !== -1) return;
  window.siteDataEarly = fetch('site-data.json?v=' + encodeURIComponent(meta('site-data-version')));
  // app.js reports a failed download; this only keeps it from counting as unhandled until then.
  window.siteDataEarly.catch(function () {});
})();
