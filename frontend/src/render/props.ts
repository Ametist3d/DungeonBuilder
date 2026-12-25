// Ink drawings for the blocking furniture the backend places in rooms.
import type { Prop } from '../types';
import { NS, UNIT, type RenderContext } from './context';

const PAD = 3;

// cells along the back and out from it, for pieces larger than one cell (generator/catalog.py)
const SIZES: Record<string, [number, number]> = {
  banquetTable: [4, 2], grandFountain: [3, 2], throneDais: [3, 2], fountain: [2, 2], colossus: [2, 2],
  tomb: [2, 2], well: [2, 2], cage: [2, 2], rubblePile: [2, 2], bookshelf: [3, 1], weaponRack: [3, 1],
  shelves: [3, 1], fireplace: [3, 1], table: [3, 1], altar: [2, 1], sarcophagus: [2, 1], bed: [1, 2],
  bedroll: [1, 2], wardrobe: [2, 1], bigChest: [2, 1], workbench: [2, 1], bench: [2, 1], woodpile: [2, 1],
};

// kinds that share a schematic symbol
const LOOKS: Record<string, string> = {
  banquetTable: 'table', grandFountain: 'fountain', throneDais: 'throne', colossus: 'statue', tomb: 'sarcophagus',
  rubblePile: 'rubble', shelves: 'bookshelf', wardrobe: 'chest', bigChest: 'chest', workbench: 'table',
  bench: 'table', woodpile: 'bookshelf', chair: 'throne',
};

function add(parent: SVGElement, tag: string, attrs: Record<string, string | number>): SVGElement {
  const el = document.createElementNS(NS, tag) as SVGElement;
  for (const [name, value] of Object.entries(attrs)) el.setAttribute(name, String(value));
  parent.appendChild(el);
  return el;
}

const circle = (g: SVGElement, cx: number, cy: number, r: number, cls = 'prop-body') =>
  add(g, 'circle', { cx, cy, r, class: cls });

const rect = (g: SVGElement, x: number, y: number, width: number, height: number, cls = 'prop-body') =>
  add(g, 'rect', { x, y, width, height, rx: 2, class: cls });

const line = (g: SVGElement, x1: number, y1: number, x2: number, y2: number) =>
  add(g, 'line', { x1, y1, x2, y2, class: 'prop-line' });

// Draws into a w x h pixel box whose top-left corner is the origin.
function draw(g: SVGElement, prop: Prop, w: number, h: number): void {
  const cx = w / 2, cy = h / 2;
  const r = Math.min(w, h) / 2 - PAD;
  const long = w >= h;

  // evenly spaced strokes across the long side
  const slats = (from: number, step: number): void => {
    for (let p = from; p < (long ? w : h) - PAD; p += step) {
      if (long) line(g, p, PAD + 2, p, h - PAD - 2);
      else line(g, PAD + 2, p, w - PAD - 2, p);
    }
  };

  switch (LOOKS[prop.kind] ?? prop.kind) {
    case 'pillar':
      circle(g, cx, cy, r);
      circle(g, cx, cy, r * 0.55, 'prop-shade');
      break;
    case 'statue':
      rect(g, PAD, PAD, w - PAD * 2, h - PAD * 2);
      circle(g, cx, cy - 3, r * 0.35, 'prop-shade');
      circle(g, cx, cy + 4, r * 0.55, 'prop-shade');
      break;
    case 'altar':
      rect(g, PAD, cy - r * 0.7, w - PAD * 2, r * 1.4);
      line(g, cx, cy - r * 0.45, cx, cy + r * 0.45);
      line(g, cx - r * 0.35, cy - r * 0.15, cx + r * 0.35, cy - r * 0.15);
      break;
    case 'fountain':
      circle(g, cx, cy, r);
      circle(g, cx, cy, r * 0.7, 'prop-water');
      circle(g, cx, cy, r * 0.22, 'prop-shade');
      break;
    case 'brazier':
      circle(g, cx, cy, r * 0.8);
      circle(g, cx, cy, r * 0.4, 'prop-fire');
      break;
    case 'bookshelf':
      rect(g, PAD, PAD, w - PAD * 2, h - PAD * 2, 'prop-wood');
      slats(PAD + 4, 5);
      break;
    case 'weaponRack':
      rect(g, PAD, PAD + 2, w - PAD * 2, h - PAD * 2 - 4, 'prop-wood');
      for (let p = PAD + 5; p < (long ? w : h) - PAD; p += 7) {
        if (long) line(g, p - 3, PAD, p + 3, h - PAD);
        else line(g, PAD, p - 3, w - PAD, p + 3);
      }
      break;
    case 'table':
      rect(g, PAD + 1, PAD + 4, w - PAD * 2 - 2, h - PAD * 2 - 8, 'prop-wood');
      slats(PAD + 10, 12);
      break;
    case 'bed':
      rect(g, PAD, PAD, w - PAD * 2, h - PAD * 2, 'prop-wood');
      rect(g, PAD + 3, PAD + 3, w - PAD * 2 - 6, 6); // pillow at the head
      break;
    case 'sarcophagus':
      rect(g, PAD + 2, PAD, w - PAD * 2 - 4, h - PAD * 2);
      rect(g, PAD + 6, PAD + 4, w - PAD * 2 - 12, h - PAD * 2 - 8, 'prop-shade');
      break;
    case 'crates':
      rect(g, PAD, PAD, 15, 15, 'prop-wood');
      line(g, PAD, PAD, PAD + 15, PAD + 15);
      rect(g, w - PAD - 12, h - PAD - 12, 12, 12, 'prop-wood');
      line(g, w - PAD - 12, h - PAD - 12, w - PAD, h - PAD);
      break;
    case 'barrels':
      for (const [x, y, size] of [[10, 10, 7], [19, 17, 6]]) {
        circle(g, x, y, size, 'prop-wood');
        circle(g, x, y, size * 0.45, 'prop-shade');
      }
      break;
    case 'sacks':
      for (const [x, y, rx, ry] of [[10, 11, 7, 6], [18, 18, 8, 6]]) {
        add(g, 'ellipse', { cx: x, cy: y, rx, ry, class: 'prop-body' });
        line(g, x - 2, y - 2, x + 2, y + 1);
      }
      break;
    case 'bedroll':
      rect(g, PAD + 2, PAD + 3, w - PAD * 2 - 4, h - PAD * 2 - 6);
      slats(PAD + 14, 8);
      break;
    case 'chest':
      rect(g, PAD + 1, PAD + 5, w - PAD * 2 - 2, h - PAD * 2 - 10, 'prop-wood');
      rect(g, cx - 3, cy + 1, 6, 6, 'prop-shade');
      break;
    case 'throne':
      rect(g, PAD, PAD, w - PAD * 2, h - PAD * 2, 'prop-shade');
      rect(g, cx - 6, cy - 5, 12, 12);
      rect(g, PAD + 2, PAD + 1, w - PAD * 2 - 4, 5, 'prop-wood'); // high back
      break;
    case 'fireplace':
      rect(g, PAD, PAD, w - PAD * 2, h - PAD * 2);
      circle(g, cx, cy, r * 0.4, 'prop-fire');
      break;
    case 'cauldron':
      circle(g, cx, cy, r * 0.85);
      circle(g, cx, cy, r * 0.55, 'prop-water');
      break;
    case 'anvil':
      circle(g, cx, cy, r, 'prop-wood');
      rect(g, cx - r * 0.7, cy - r * 0.3, r * 1.4, r * 0.6, 'prop-shade');
      break;
    case 'cage':
      rect(g, PAD, PAD, w - PAD * 2, h - PAD * 2);
      for (let p = PAD + 5; p < w - PAD; p += 5) line(g, p, PAD, p, h - PAD);
      break;
    case 'well':
      circle(g, cx, cy, r);
      circle(g, cx, cy, r * 0.65, 'prop-shade');
      break;
    case 'urns':
      for (const [x, y, size] of [[11, 11, 7], [20, 19, 5]]) {
        circle(g, x, y, size);
        circle(g, x, y, size * 0.45, 'prop-shade');
      }
      break;
    case 'crystals':
      for (const [dx, dy] of [[0, -1], [0.87, 0.5], [-0.87, 0.5]]) {
        add(g, 'polygon', {
          points: `${cx - dy * 3},${cy + dx * 3} ${cx + dx * r},${cy + dy * r} ${cx + dy * 3},${cy - dx * 3}`,
          class: 'prop-water',
        });
      }
      break;
    case 'rubble':
      for (const [x, y, size] of [[11, 12, 7], [20, 18, 6], [10, 22, 3]]) circle(g, x, y, size, 'prop-shade');
      break;
    case 'bones':
      line(g, PAD + 2, h - PAD - 2, w - PAD - 2, cy);
      line(g, PAD + 2, cy, w - PAD - 2, h - PAD - 2);
      circle(g, cx, cy - 5, r * 0.35);
      break;
    default:
      rect(g, PAD, PAD, w - PAD * 2, h - PAD * 2);
  }
}

// Symbols are drawn with their back at the top, then turned to where the back points.
export function renderProps(ctx: RenderContext): void {
  for (const prop of ctx.props) {
    // a backend without drawing positions also has the old sizes: keep to its footprint
    const [length, depth] = prop.cx === undefined ? [prop.w, prop.h] : SIZES[prop.kind] ?? [1, 1];
    const [px, py] = ctx.toPx(prop.cx ?? prop.x + prop.w / 2, prop.cy ?? prop.y + prop.h / 2);
    const w = length * UNIT, h = depth * UNIT;
    const turn = prop.facing === undefined ? 0 : prop.facing + 90;
    const mirror = prop.flipX ? ' scale(-1 1)' : '';
    const g = add(ctx.svg, 'g', {
      class: `prop prop-${prop.kind}`,
      transform: `translate(${px} ${py}) rotate(${turn})${mirror} translate(${-w / 2} ${-h / 2})`,
    });
    add(g, 'title', {}).textContent = prop.kind;
    draw(g, prop, w, h);
  }
}
