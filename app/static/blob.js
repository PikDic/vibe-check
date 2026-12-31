/* Every review is a character. Its outline is the loudness of the voice, its colour and mouth are the mood. */
export const Blob5 = (() => {
  const N = 28;
  const levels = (shape, seed) => {
    if (/[1-9]/.test(shape || '')) return [...shape].map(Number);
    let x = (seed * 7919 + 13) % 2147483647;
    return Array.from({length: N}, () => (x = (x * 48271) % 2147483647) % 5);
  };
  // Closed smooth curve through N points; the ends are blended so the loop has no seam.
  function outline(v, base = 66, reach = 3.1) {
    const n = v.length,
      soft = v.map((_, i) => (v[(i + n - 1) % n] + 2 * v[i] + v[(i + 1) % n]) / 4);
    const p = soft.map((x, i) => {
      const a = (i / n) * 2 * Math.PI - Math.PI / 2,
        r = base + reach * x;
      return [100 + r * Math.cos(a), 100 + r * Math.sin(a)];
    });
    let d = `M${p[0].map(x => x.toFixed(1))}`;
    for (let i = 0; i < n; i++) {
      const [a, b, c, e] = [p[(i + n - 1) % n], p[i], p[(i + 1) % n], p[(i + 2) % n]];
      d += `C${[b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6, c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6, ...c].map(x => x.toFixed(1))}`;
    }
    return d + 'Z';
  }
  const mouths = {
    happy: 'M74 112C82 136 118 136 126 112',
    mixed: 'M80 122H120',
    unhappy: 'M76 130C84 110 116 110 124 130',
    none: 'M88 122H112',
  };
  const svg = (mood, shape, seed = 1) =>
    `<svg class="v" viewBox="0 0 200 200" aria-hidden="true"><path class="b" d="${outline(levels(shape, seed))}"/><ellipse class="e" cx="80" cy="86" rx="6" ry="9"/><ellipse class="e" cx="120" cy="86" rx="6" ry="9"/><path class="m" d="${mouths[mood] || mouths.none}"/></svg>`;
  return {svg, outline, levels, mouths, N};
})();
