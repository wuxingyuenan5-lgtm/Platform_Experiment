import type { CSSOptions } from 'vite';

type PostCss = Exclude<CSSOptions['postcss'], string | undefined>;

// Older research views contain literal light colours in scoped styles. Supply
// theme fallbacks at build time so lazy chunks need no client-side CSS rewriting.
function nightToken(literal: string, prop: string) {
  let hex = literal.toLowerCase().replace('white', '#ffffff').replace('black', '#000000').slice(1);
  if (hex.length === 3) hex = hex.replace(/./g, '$&$&');
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const lightness = r * 0.24 + g * 0.66 + b * 0.1;
  const spread = Math.max(r, g, b) - Math.min(r, g, b);
  // Keep financial series, signed returns and status indicators in their own colours.
  if (spread > 10 && (r > b || g > b || r > g)) return literal;
  if (spread > 68) {
    return prop === 'color' && lightness < 150 ? `var(--night-link, ${literal})` : literal;
  }
  let role: string | undefined;
  if (prop.startsWith('background') && lightness > 211) {
    role = lightness > 251 ? 'paper' : 'surface';
  } else if (prop.startsWith('border') && lightness > 154) {
    role = 'edge';
  } else if (prop === 'color' && lightness < 170) {
    role = lightness < 53 ? 'ink' : lightness < 93 ? 'body' : 'dim';
  }
  return role ? `var(--night-${role}, ${literal})` : literal;
}

export const viewColors: NonNullable<PostCss['plugins']>[number] = {
  postcssPlugin: 'vg-view-colors',
  Once(root) {
    const file = root.source?.input.file?.replace(/\\/g, '/') || '';
    if (!/\/src\/(views|components)\//.test(file) || /\/(landing|Brand)\//.test(file)) return;
    root.walkDecls(
      /^(color|background(-color|-image)?|border(-(left|right|top|bottom))?(-color)?)$/,
      (decl) => {
        if (/(var|url)\(/.test(decl.value)) return;
        // Don't remap any stop of a multicolour scale or heatmap.
        if (/gradient\(/.test(decl.value) && !/#fff\b|#ffffff\b|\bwhite\b/i.test(decl.value))
          return;
        decl.value = decl.value.replace(
          /#(?:[a-f\d]{6}|[a-f\d]{3})\b|\b(?:white|black)\b/gi,
          (literal) => nightToken(literal, decl.prop),
        );
      },
    );
  },
};
