import {api} from './api.js';
import {$, el, when} from './ui.js';

const message = (name, shop, link) =>
  'https://wa.me/?text=' +
  encodeURIComponent(`Hi ${name}, ${shop} se. Kaisa raha? Bas 5 second mein bolo: ${link}`);

function state(ask) {
  if (ask.answered) return el('span', {className: 'yes', textContent: 'Answered'});
  return el('span', {textContent: ask.opened ? 'Opened' : 'Not opened yet'});
}

export async function drawAsks(shop) {
  const {month, asks} = await api('/asks');
  $('#asksum').textContent = month.sent ? `${month.answered} of ${month.sent} answered` : 'Nobody asked yet';
  $('#asks').replaceChildren(
    ...(asks.length
      ? asks.map(ask =>
          el(
            'div',
            {className: 'a1'},
            el(
              'div',
              {},
              el('b', {textContent: ask.name}),
              el('br'),
              el('span', {textContent: when(ask.at)}),
            ),
            state(ask),
            !ask.answered &&
              el('a', {
                href: message(ask.name, shop, ask.link),
                target: '_blank',
                rel: 'noopener',
                textContent: 'Send again',
              }),
          ),
        )
      : [
          el('p', {
            className: 'quiet',
            textContent: 'Each link you make shows up here, so you can see who opened it and who answered.',
          }),
        ]),
  );
}

export function setUpAsk(shop) {
  $('#askform').onsubmit = async event => {
    event.preventDefault();
    // Opened before the request: phones block windows that open after a wait.
    const tab = window.open('about:blank', '_blank');
    const name = $('#askname').value.trim();
    try {
      const {link} = await api('/asks', 'POST', {name, spot: Number($('#askspot').value)});
      const url = message(name, shop(), link);
      if (tab) {
        tab.opener = null;
        tab.location = url;
      } else location.href = url;
      $('#askname').value = '';
      $('#askerr').textContent = '';
      await drawAsks(shop());
    } catch (error) {
      tab?.close();
      $('#askerr').textContent = error.message;
    }
  };
}
