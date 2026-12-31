import {api} from './api.js';
import {$, el} from './ui.js';

function spotCard(spot, me, refresh) {
  const link = `${me.base}/r/${spot.code}`;
  const edit = async () => {
    const question = prompt('What should this code ask? Leave empty for “How was it?”', spot.question);
    if (question === null) return;
    try {
      await api(`/spots/${spot.id}`, 'PUT', {name: spot.name, question: question.slice(0, 60)});
      await refresh();
    } catch (error) {
      alert(error.message);
    }
  };
  const turnOff = async () => {
    if (!confirm(`Turn off the code “${spot.name}”? Printed copies will stop working. Its reviews stay.`))
      return;
    await api(`/spots/${spot.id}`, 'DELETE');
    await refresh();
  };
  const poster = `/poster/${spot.code}`;
  return el(
    'div',
    {className: 'sp'},
    el('img', {src: `/qr/${spot.code}.svg`, alt: `QR code for ${spot.name}`}),
    el(
      'div',
      {},
      el('h3', {textContent: spot.name}),
      el('p', {textContent: spot.question || 'How was it?'}),
      el(
        'div',
        {className: 'links'},
        el('a', {href: poster, target: '_blank', textContent: 'Print poster'}),
        me.whatsapp && el('a', {href: `${poster}?web=1`, target: '_blank', textContent: 'Poster without WhatsApp'}),
        el('a', {href: link, target: '_blank', textContent: 'Try it'}),
        el('button', {className: 'plain', textContent: 'Edit question', onclick: edit}),
        el('button', {className: 'plain', textContent: 'Turn off', onclick: turnOff}),
      ),
    ),
  );
}

function fillSelect(select, options) {
  const before = select.value;
  select.replaceChildren(...options);
  if (options.some(option => option.value === before)) select.value = before;
}

export function drawSetup(me, refresh) {
  const option = spot => el('option', {value: String(spot.id), textContent: spot.name});
  fillSelect($('#spot'), [el('option', {value: '', textContent: 'All codes'}), ...me.spots.map(option)]);
  fillSelect($('#askspot'), me.spots.map(option));
  $('#spots').replaceChildren(...me.spots.map(spot => spotCard(spot, me, refresh)));
  $('#watext').textContent = !me.whatsapp
    ? 'WhatsApp is not set up on this server yet, so your codes open the web page.'
    : me.whatsapp_linked
      ? 'Your WhatsApp is connected. Unhappy customers show up there, and you can answer them from it.'
      : 'Your codes open a WhatsApp chat. Connect your own WhatsApp to hear about unhappy customers and answer them from your phone. They never see your number, and you never see theirs.';
  $('#waconnect').hidden = !me.whatsapp || me.whatsapp_linked;
  $('#wacut').hidden = !me.whatsapp_linked;
  $('#s-name').value = me.shop;
  $('#s-google').value = me.google_url;
  $('#s-days').value = me.keep_days;
  $('#s-mail').value = me.alert_email;
  $('#mailnote').hidden = me.alerts_ready;
}

export function setUpSetup(refresh) {
  $('#addspot').onsubmit = async event => {
    event.preventDefault();
    try {
      await api('/spots', 'POST', {name: $('#spotname').value, question: $('#spotq').value});
      event.target.reset();
      await refresh();
    } catch (error) {
      alert(error.message);
    }
  };
  $('#waconnect').onclick = async () => {
    const tab = window.open('about:blank', '_blank'); // before the request, or phones block it
    try {
      const {link} = await api('/whatsapp/link', 'POST');
      if (tab) {
        tab.opener = null;
        tab.location = link;
      } else location.href = link;
      $('#waerr').textContent = 'Press send in WhatsApp, then come back here.';
    } catch (error) {
      tab?.close();
      $('#waerr').textContent = error.message;
    }
  };
  $('#wacut').onclick = async () => {
    await api('/whatsapp/link', 'DELETE');
    await refresh();
  };
  $('#settings').onsubmit = async event => {
    event.preventDefault();
    const note = $('#seterr');
    try {
      await api('/settings', 'PUT', {
        shop: $('#s-name').value,
        google_url: $('#s-google').value,
        keep_days: Number($('#s-days').value),
        alert_email: $('#s-mail').value.trim(),
      });
      await refresh();
      note.textContent = 'Saved.';
    } catch (error) {
      note.textContent = error.message;
    }
  };
}
