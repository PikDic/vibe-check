import {Blob5} from '../blob.js';
import {api} from './api.js';
import {$, character, el} from './ui.js';

const TINTS = [
  {ground: '#ffb703', text: '#1b1306', body: '#17b8a0', small: '#1b1306'},
  {ground: '#17b8a0', text: '#1b1306', body: '#ffffff', small: '#1b1306'},
  {ground: '#1b1306', text: '#ffffff', body: '#ffb703', small: '#ffb703'},
];
let quotes = [];
let picked = null;
let tint = 0;
let shopName = '';

function wrap(context, text, width) {
  const lines = [''];
  for (const word of text.split(/\s+/)) {
    const longer = lines.at(-1) ? `${lines.at(-1)} ${word}` : word;
    if (context.measureText(longer).width <= width || !lines.at(-1)) lines[lines.length - 1] = longer;
    else lines.push(word);
  }
  return lines;
}

function drawFace(context, quote, colour) {
  context.save();
  context.translate(600, 560);
  context.scale(2.7, 2.7);
  context.fillStyle = colour;
  context.fill(new Path2D(Blob5.outline(Blob5.levels(quote.shape, quote.id))));
  context.fillStyle = '#1b1306';
  for (const x of [80, 120]) {
    context.beginPath();
    context.ellipse(x, 86, 6, 9, 0, 0, 7);
    context.fill();
  }
  context.lineWidth = 5;
  context.lineCap = 'round';
  context.strokeStyle = '#1b1306';
  context.stroke(new Path2D(Blob5.mouths.happy));
  context.restore();
}

async function drawPicture() {
  if (!picked) return;
  const {ground, text, body, small} = TINTS[tint];
  const context = $('#card').getContext('2d');
  await Promise.all([
    document.fonts.load('90px Modak', picked.text),
    document.fonts.load('600 40px Hind', shopName),
  ]);
  context.fillStyle = ground;
  context.fillRect(0, 0, 1080, 1080);
  drawFace(context, picked, body);
  // Biggest size at which the words fit above the character.
  let size = 150;
  let lines;
  do {
    size -= 6;
    context.font = `${size}px Modak, Hind, sans-serif`;
    lines = wrap(context, picked.text, 930);
  } while (
    size > 48 &&
    (lines.length * size > 560 || lines.some(line => context.measureText(line).width > 930))
  );
  context.fillStyle = text;
  lines.forEach((line, i) => context.fillText(line, 72, 90 + size * 0.8 + i * size));
  context.fillStyle = small;
  context.font = '600 44px Hind, sans-serif';
  wrap(context, shopName, 560)
    .slice(0, 2)
    .forEach((line, i, all) => context.fillText(line, 72, 950 - (all.length - 1 - i) * 50));
  context.fillStyle = text;
  context.font = '400 32px Hind, sans-serif';
  context.fillText('Said by a customer in 5 seconds', 72, 1005);
}

const picture = () =>
  new Promise(done => $('#card').toBlob(blob => done(new File([blob], 'review.png', {type: 'image/png'}))));

function pick(quote) {
  picked = quote;
  for (const button of $('#quotes').children)
    button.setAttribute('aria-pressed', button.dataset.id == quote.id);
  drawPicture();
}

export async function drawPraise(shop) {
  shopName = shop;
  quotes = await api('/praise');
  $('#studio').hidden = !quotes.length;
  $('#nopraise').hidden = quotes.length > 0;
  $('#nopraise').textContent =
    'Nothing to share yet. After a happy review, customers can switch on “can post my words online”. Those reviews land here.';
  $('#quotes').replaceChildren(
    ...quotes.map(quote => {
      const button = character({...quote, mood: 'happy'}, {onclick: () => pick(quote)});
      button.append(el('span', {textContent: quote.text}));
      button.dataset.id = quote.id;
      return button;
    }),
  );
  if (quotes.length) pick(quotes.find(quote => quote.id === picked?.id) || quotes[0]);
}

export function setUpPraise() {
  $('#tint').onclick = () => {
    tint = (tint + 1) % TINTS.length;
    drawPicture();
  };
  $('#save').onclick = async () => {
    const link = el('a', {href: URL.createObjectURL(await picture()), download: 'review.png'});
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  };
  $('#post').hidden = !navigator.canShare?.({files: [new File([''], 'a.png', {type: 'image/png'})]});
  $('#post').onclick = async () => navigator.share({files: [await picture()]}).catch(() => {});
}
