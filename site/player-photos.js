/*!
 * player-photos.js — player headshot / avatar helpers (no build step)
 * --------------------------------------------------------------------------
 * Real NBA players (NBA.com ids) are served from the NBA's official headshot
 * CDN. Everyone else (2026 rookies tracked via ESPN ids, synthetic draft
 * class, etc.) gets a deterministic initials-based SVG avatar encoded as a
 * data URI, so the UI never shows a broken image and works fully offline.
 * Broken headshots silently fall back to the initials avatar via onerror.
 */

(function (global) {
  'use strict';

  var NBA_ID_MIN = 1;
  var NBA_ID_MAX = 1700000;
  var HEADSHOT_TPL =
    'https://ak-static.cms.nba.com/wp-content/uploads/headshots/nba/latest/260x190/{id}.png';

  function hashCode(str) {
    var s = String(str == null ? '' : str),
      h = 0,
      i;
    for (i = 0; i < s.length; i++) {
      h = ((h << 5) - h + s.charCodeAt(i)) | 0; // eslint-disable-line no-bitwise
    }
    return h;
  }

  function nameColor(name) {
    var h = Math.abs(hashCode(name));
    var r = 110 + (h % 145);
    var g = 110 + ((h / 145 | 0) % 145); // eslint-disable-line no-bitwise
    var b = 110 + ((h / 21025 | 0) % 145); // eslint-disable-line no-bitwise
    return (
      '#' +
      [r, g, b]
        .map(function (v) {
          return v.toString(16).padStart(2, '0');
        })
        .join('')
    );
  }

  function initials(name) {
    var parts = String(name == null ? '' : name)
      .trim()
      .split(/\s+/)
      .filter(Boolean);
    if (!parts.length) return '?';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  function initialsAvatar(name, size) {
    var ini = initials(name);
    var color = nameColor(name);
    var textY = size / 2 + size * 0.10;
    var fontSize = size * 0.44;
    var svg =
      '<svg xmlns="http://www.w3.org/2000/svg" width="' +
      size +
      '" height="' +
      size +
      '" viewBox="0 0 ' +
      size +
      ' ' +
      size +
      '">' +
      '<circle cx="' +
      size / 2 +
      '" cy="' +
      size / 2 +
      '" r="' +
      size / 2 +
      '" fill="' +
      color +
      '"/>' +
      '<text x="' +
      size / 2 +
      '" y="' +
      textY +
      '" font-family="Arial,Helvetica,sans-serif" font-size="' +
      fontSize +
      '" font-weight="800" fill="#ffffff" text-anchor="middle" dominant-baseline="central">' +
      ini +
      '</text>' +
      '</svg>';
    return 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
  }

  function isNbaId(id) {
    var n = Number(id);
    return Number.isFinite(n) && n >= NBA_ID_MIN && n <= NBA_ID_MAX;
  }

  function nbaHeadshotUrl(id) {
    return isNbaId(id) ? HEADSHOT_TPL.replace('{id}', String(id)) : null;
  }

  function escapeAttr(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function playerPhotoUrl(id, name) {
    var url = nbaHeadshotUrl(id);
    return url || initialsAvatar(name, 36);
  }

  function playerAvatarHtml(id, name, size) {
    size = size || 36;
    var url = nbaHeadshotUrl(id);
    var fallback = initialsAvatar(name, size);
    var cls = size >= 32 ? 'nba-avatar' : 'nba-avatar-sm';
    var alt = escapeAttr(name);
    if (url) {
      return (
        '<img src="' +
        url +
        '" loading="lazy" decoding="async" class="' +
        cls +
        '" style="width:' +
        size +
        'px;height:' +
        size +
        'px" alt="' +
        alt +
        '" title="' +
        alt +
        '" onerror="this.src=\'' +
        fallback +
        '\';">'
      );
    }
    return (
      '<img src="' +
      fallback +
      '" loading="lazy" decoding="async" class="' +
      cls +
      '" style="width:' +
      size +
      'px;height:' +
      size +
      'px" alt="' +
      alt +
      '" title="' +
      alt +
      '">'
    );
  }

  global.PlayerPhotos = {
    url: playerPhotoUrl,
    html: playerAvatarHtml,
    initials: initialsAvatar,
  };
})(typeof window !== 'undefined' ? window : this);
