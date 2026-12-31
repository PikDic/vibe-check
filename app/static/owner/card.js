import {api} from './api.js';
import {MOODS, TOPICS, character, el, play, when} from './ui.js';

const STATUS = {
  pending: 'Listening to this one…',
  silent: 'Nobody spoke in this recording.',
  failed: 'This recording could not be read.',
};

export function words(review) {
  if (STATUS[review.status]) return el('span', {textContent: STATUS[review.status]});
  if (review.face) return el('span', {textContent: 'Tapped a face, no words.'});
  if (review.status === 'unclear')
    return el('span', {textContent: `Hard to hear. It may have been: “${review.text}”`});
  return el('q', {textContent: review.text});
}

export function tags(review) {
  return Object.entries(review.topics).map(([topic, verdict]) =>
    el('span', {className: `tag ${verdict}`, textContent: `${TOPICS[topic]}: ${verdict}`}),
  );
}

function reason(review) {
  if (review.serious === 'unclear') return 'Please play this one.';
  return review.serious[0].toUpperCase() + review.serious.slice(1);
}

function moodSelect(review, save) {
  const select = el('select', {onchange: event => event.target.value && save({mood: event.target.value})});
  select.setAttribute('aria-label', 'Correct the mood');
  if (!review.mood) select.append(el('option', {value: '', textContent: 'Set the mood'}));
  for (const [mood, name] of Object.entries(MOODS)) {
    select.append(el('option', {value: mood, textContent: name, selected: mood === review.mood}));
  }
  return select;
}

function topicSelect(review, save) {
  const select = el(
    'select',
    {
      onchange: event => {
        const [topic, verdict] = event.target.value.split(':');
        const topics = {...review.topics};
        if (verdict === 'none') delete topics[topic];
        else topics[topic] = verdict;
        save({topics});
      },
    },
    el('option', {value: '', textContent: 'Correct a topic'}),
  );
  select.setAttribute('aria-label', 'Correct a topic');
  for (const [topic, name] of Object.entries(TOPICS)) {
    const now = review.topics[topic];
    if (now !== 'good') select.append(el('option', {value: `${topic}:good`, textContent: `${name}: good`}));
    if (now !== 'bad') select.append(el('option', {value: `${topic}:bad`, textContent: `${name}: bad`}));
    if (now) select.append(el('option', {value: `${topic}:none`, textContent: `${name}: not mentioned`}));
  }
  return select;
}

function whatsapp(phone, shop) {
  const number = phone.replace(/\D/g, '').replace(/^0?(\d{10})$/, '91$1');
  return (
    `https://wa.me/${number}?text=` +
    encodeURIComponent(`Namaste, ${shop} se. Aapke review ke liye thank you. `)
  );
}

const ARRIVED = {
  queued: 'Sending',
  waiting: 'Not delivered yet. WhatsApp only lets us write within 24 hours of their last message.',
  failed: 'WhatsApp did not deliver this.',
};
const CASE = {
  replied: 'You answered. We will ask them if it is sorted.',
  asked: 'We asked if it is sorted. No answer yet.',
  sorted: 'Sorted, says the customer.',
  unreachable: 'Their number was deleted before they said if it was sorted.',
  quiet: 'They never said if it was sorted.',
};

/** What was said after the review, oldest first. */
function talk(review) {
  const who = {app: 'We asked', customer: 'They said', shop: 'You'};
  return el(
    'ol',
    {className: 'talk'},
    ...review.talk.map(line =>
      el(
        'li',
        {className: line.who},
        el('b', {textContent: who[line.who]}),
        el('span', {textContent: line.text}),
        line.audio &&
          el('audio', {controls: true, preload: 'none', src: `/api/talk/${line.id}/audio`}),
        ARRIVED[line.sent] && el('small', {textContent: ARRIVED[line.sent]}),
      ),
    ),
  );
}

/** Answer box for a complaint that came in on WhatsApp. The customer closes it, not the shop. */
function answerBox(review, changed, dismiss) {
  const send = async (path, body) => {
    try {
      await api(`/reviews/${review.id}/${path}`, 'POST', body);
    } catch (error) {
      alert(error.message);
    }
    await changed();
  };
  const input = el('input', {maxLength: 1000, required: true, placeholder: 'Say what you will do about it'});
  input.setAttribute('aria-label', 'Your answer');
  const form = el('form', {className: 'acts'}, input, el('button', {className: 'solid', textContent: 'Send'}));
  form.onsubmit = event => {
    event.preventDefault();
    send('reply', {text: input.value});
  };
  // A happy review that only sounds serious may be a false alarm, so the shop can put it away.
  if (review.mood === 'happy')
    form.append(
      el('button', {type: 'button', textContent: 'Nothing wrong here', onclick: dismiss}),
    );
  if (review.case === 'replied')
    form.append(
      el('button', {type: 'button', textContent: 'Ask now if it is sorted', onclick: () => send('sorted')}),
    );
  return form;
}

/** A review. `urgent` ones carry their reason, ways to reach the customer, and a Done button. */
export function card(review, {urgent = false, shop = '', changed}) {
  const save = async change => {
    try {
      await api(`/reviews/${review.id}`, 'PATCH', change);
    } catch (error) {
      alert(error.message);
    }
    await changed();
  };
  const face = character(review, {
    disabled: !review.audio,
    onclick: event => play(review, event.currentTarget),
  });
  if (review.audio) face.dataset.a = '';
  face.setAttribute('aria-label', review.audio ? 'Play the recording' : MOODS[review.mood] || 'No mood');

  const body = el('div', {className: 't1'});
  if (urgent && review.serious) body.append(el('span', {className: 'why', textContent: reason(review)}));
  body.append(words(review));
  body.append(
    el(
      'div',
      {className: 'meta'},
      ...tags(review),
      el('span', {textContent: `${when(review.at)}, ${review.spot}`}),
    ),
  );
  if (review.note && !urgent)
    body.append(el('span', {className: 'meta', textContent: `You noted: ${review.note}`}));
  if (review.status === 'done' && !review.face && !urgent) {
    if (!review.mood)
      body.append(
        el('span', {className: 'meta', textContent: 'Not sorted: the review model is not installed.'}),
      );
    else if (review.unsure || review.unclear)
      body.append(el('span', {className: 'meta', textContent: 'Not sure about this one. Play it to check.'}));
  }

  if (review.talk.length) body.append(talk(review));
  if (CASE[review.case]) body.append(el('span', {className: `state ${review.case}`, textContent: CASE[review.case]}));

  if (urgent && review.case && review.reachable) {
    body.append(answerBox(review, changed, () => save({handled: true})));
  } else if (urgent) {
    const actions = el('div', {className: 'acts'});
    if (review.phone) {
      actions.append(
        el('a', {className: 'solid', href: `tel:${review.phone}`, textContent: `Call ${review.phone}`}),
        el('a', {
          className: 'soft',
          href: whatsapp(review.phone, shop),
          target: '_blank',
          rel: 'noopener',
          textContent: 'WhatsApp',
        }),
      );
    }
    if (review.serious !== 'unclear' && !review.phone)
      actions.append(
        el('p', {
          className: 'quiet',
          textContent: "They left no number, so you can't reach them. Fix it for the next one.",
        }),
      );
    const note = el('input', {maxLength: 200, placeholder: 'What did you do? (optional)'});
    note.setAttribute('aria-label', 'What did you do?');
    actions.append(
      note,
      el('button', {
        className: review.phone ? '' : 'solid',
        textContent: 'Done',
        onclick: () => save({handled: true, note: note.value}),
      }),
    );
    body.append(actions);
  } else if (review.status !== 'pending') {
    body.append(
      el(
        'details',
        {className: 'fix'},
        el('summary', {textContent: review.corrected ? 'You corrected this' : 'Got it wrong?'}),
        el('div', {className: 'acts'}, moodSelect(review, save), topicSelect(review, save)),
      ),
    );
  }
  return el('article', {className: 'r'}, face, body);
}
