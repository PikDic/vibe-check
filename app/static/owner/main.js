import {Blob5} from '../blob.js';
import {api, setLoggedIn} from './api.js';
import {drawAsks, setUpAsk} from './ask.js';
import {card} from './card.js';
import {drawFixes, drawHome, setUpFixes} from './home.js';
import {drawPraise, setUpPraise} from './praise.js';
import {drawSetup, setUpSetup} from './setup.js';
import {$, MOODS, el, isPlaying} from './ui.js';

const VIEWS = {
  home: ['Today', '<path d="M4 11l8-7 8 7v9H4z"/>'],
  reviews: ['Reviews', '<path d="M4 5h16v11H10l-5 4v-4H4z"/>'],
  ask: ['Ask', '<path d="M4 12l16-8-6 16-3-7z"/>'],
  praise: ['Show off', '<path d="M12 4l2.5 5 5.5.8-4 3.900 1 5.5-5-2.700-5 2.700 1-5.5-4-3.900 5.5-.8z"/>'],
  setup: ['Codes', '<path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2M20 14v6h-6"/>'],
};
let me = null;
let data = null;
let seen = '';
let filter = '';

const currentView = () => (VIEWS[location.hash.slice(1)] ? location.hash.slice(1) : 'home');

function drawNav() {
  $('#nav').replaceChildren(
    ...Object.entries(VIEWS).map(([view, [name, icon]]) => {
      const link = el('a', {href: `#${view}`});
      link.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${icon}</svg>`;
      link.append(name);
      if (view === 'home' && data?.needs.length)
        link.append(el('em', {textContent: data.needs.length, title: 'Waiting for you'}));
      if (view === currentView()) link.setAttribute('aria-current', 'page');
      return link;
    }),
  );
}

function drawReviews() {
  const choices = {'': 'Everyone', ...MOODS};
  $('#filter').replaceChildren(
    ...Object.entries(choices).map(([mood, name]) => {
      const button = el('button', {
        textContent: name,
        onclick: () => {
          filter = mood;
          drawReviews();
        },
      });
      button.setAttribute('aria-pressed', mood === filter);
      return button;
    }),
  );
  const list = data.reviews.filter(review => !filter || review.mood === filter);
  $('#list').replaceChildren(
    ...(list.length
      ? list.map(review => card(review, {shop: me.shop, changed: reload}))
      : [el('p', {className: 'quiet', textContent: 'Nothing here yet.'})]),
  );
}

async function load() {
  const spot = $('#spot').value;
  const answer = await api(`/reviews?days=${$('#days').value}${spot ? `&spot=${spot}` : ''}`);
  const text = JSON.stringify(answer);
  if (text === seen) return;
  seen = text;
  data = answer;
  drawHome(data, me.shop, reload);
  drawReviews();
  drawNav();
}

async function reload() {
  seen = '';
  await load();
}

async function refresh() {
  me = await api('/me');
  $('#name').textContent = me.shop;
  drawSetup(me, refresh);
}

async function showView() {
  const view = currentView();
  for (const box of document.querySelectorAll('[data-view]')) box.hidden = box.dataset.view !== view;
  drawNav();
  scrollTo(0, 0);
  if (view === 'ask') await drawAsks(me.shop);
  if (view === 'praise') await drawPraise(me.shop);
}

async function start() {
  await refresh();
  setLoggedIn(true);
  $('#door').hidden = true;
  $('#app').hidden = false;
  await Promise.all([load(), drawFixes()]);
  await showView();
}

let signingUp = true;
function drawDoor() {
  $('#shopbox').hidden = !signingUp;
  $('#entertitle').textContent = signingUp ? 'Open your shop' : 'Welcome back';
  $('#go').textContent = signingUp ? 'Start' : 'Log in';
  $('#swap').textContent = signingUp ? 'I already have a shop' : 'Open a new shop';
  $('#pw').autocomplete = signingUp ? 'new-password' : 'current-password';
  $('#entererr').textContent = '';
}

$('#swap').onclick = () => {
  signingUp = !signingUp;
  drawDoor();
};
$('#enter').onsubmit = async event => {
  event.preventDefault();
  const form = {login: $('#login').value, password: $('#pw').value};
  try {
    if (signingUp) {
      await api('/signup', 'POST', {...form, shop: $('#shopname').value});
      location.hash = 'setup';
    } else await api('/login', 'POST', form);
    await start();
  } catch (error) {
    $('#entererr').textContent = error.message;
  }
};
$('#out').onclick = async () => {
  await api('/logout', 'POST');
  location.href = '/';
};
$('#days').onchange = load;
$('#spot').onchange = load;
window.onhashchange = () => me && showView();
$('#crew').innerHTML = [
  ['happy', '1379854213698742136985421369', 1],
  ['unhappy', '9219229192291929219229192291', 2],
  ['mixed', '4555666777666555444555666555', 3],
  ['happy', '2648264826482648264826482648', 4],
]
  .map(([mood, shape, id]) => `<span class="${mood}">${Blob5.svg(mood, shape, id)}</span>`)
  .join('');
setUpFixes();
setUpAsk(() => me.shop);
setUpPraise();
setUpSetup(refresh);

// Redrawing would stop a clip, or close something the owner has open, so it waits.
const busy = () =>
  isPlaying() || document.activeElement?.tagName === 'SELECT' || document.querySelector('details.fix[open]') ||
  [...document.querySelectorAll('.r input')].some(input => input.value);
setInterval(() => {
  if (me && !document.hidden && !busy()) load().catch(() => {});
}, 5000);
window.onfocus = () => me && currentView() === 'setup' && !me.whatsapp_linked && me.whatsapp && refresh().catch(() => {});
start().catch(() => {
  $('#door').hidden = false;
});
