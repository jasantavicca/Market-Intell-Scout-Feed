// Captured from https://marketinteloutlook.com/ on 2026-12-07.
var GRADES = {confirmed: 1, corroborated: 1, 'single-source': 1, unverified: 1};
function isHttpUrl(u) { return typeof u === 'string' && /^https?:\/\//i.test(u); }
      function validItem(it) {
        if (!it || typeof it !== 'object') return false;
        if (typeof it.id !== 'string' || !it.id) return false;
        if (typeof it.title !== 'string' || !it.title) return false;
        if (typeof it.summary !== 'string' || !it.summary) return false;
        if (isNaN(Date.parse(it.observed_at))) return false;
        if (!GRADES[it.evidence_grade]) return false;
        if (!Array.isArray(it.sources) || it.sources.length === 0) return false;
        return it.sources.every(function (s) {
          return s && typeof s.title === 'string' && s.title && isHttpUrl(s.url);
        });
      }
      function validFeed(feed) {
        if (!feed || typeof feed !== 'object') return false;
        if (feed.feed_version !== 'scout-feed-v1') return false;
        if (isNaN(Date.parse(feed.generated_at))) return false;
        if (typeof feed.as_of_et !== 'string' || !feed.as_of_et) return false;
        if (!Array.isArray(feed.items) || feed.items.length === 0) return false;
        return feed.items.every(validItem);
      }

module.exports = validFeed;
