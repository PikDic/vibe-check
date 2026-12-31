import {Blob5} from '../blob.js';

export const $ = selector => document.querySelector(selector);

export function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(child => child != null && child !== false));
  return node;
}

export const TOPICS = {
  staff: 'Staff',
  wait: 'Waiting',
  quality: 'Quality of work',
  price: 'Price',
  clean: 'Cleanliness',
  place: 'Place',
};
export const MOODS = {happy: 'Happy', mixed: 'Mixed', unhappy: 'Unhappy'};

export const when = seconds =>
  new Date(seconds * 1000).toLocaleString('en-IN', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
    timeZone: 'Asia/Kolkata',
  });

export const people = n => (n === 1 ? '1 person' : `${n} people`);

// One round button drawn as the review's character. Blob5 builds the markup from numbers only, never from what people said.
export function character(review, props = {}) {
  const button = el('button', {type: 'button', ...props});
  button.classList.add(review.mood || 'none');
  button.innerHTML = Blob5.svg(review.mood || 'none', review.shape, review.id);
  return button;
}

// Only one recording plays at a time.
const player = new Audio();
let playingButton = null;

function stopped() {
  playingButton?.classList.remove('playing');
  playingButton = null;
}
player.onpause = stopped;
player.onended = stopped;
player.onerror = () => {
  if (playingButton) alert('This recording could not be played.');
  stopped();
};

export const isPlaying = () => !player.paused;

export function play(review, button) {
  const same = playingButton === button;
  player.pause();
  stopped();
  if (same) return;
  playingButton = button;
  button.classList.add('playing');
  player.src = `/api/reviews/${review.id}/audio`;
  player.play().catch(() => {});
}
