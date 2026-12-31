import {api} from './api.js';
import {card, tags, words} from './card.js';
import {$, MOODS, TOPICS, character, el, people, play, when} from './ui.js';

const PERIOD = {1: 'yesterday', 7: 'the 7 days before', 14: 'the 14 days before', 30: 'the 30 days before'};
const FIX = {
  staff: 'Work on the welcome',
  wait: 'Cut the waiting',
  quality: 'Fix the work',
  price: 'Explain the price',
  clean: 'Clean up',
  place: 'Sort out the place',
};
const LOVE = {
  staff: 'They love your people',
  wait: 'They love how fast you are',
  quality: 'They love your work',
  price: 'They love your prices',
  clean: 'They love how clean it is',
  place: 'They love the place',
};
const TIPS = {
  staff: [
    'Greet everyone who walks in, even when busy.',
    'Play two of these clips to the team, good and bad.',
  ],
  wait: ['Say the real waiting time when people arrive.', 'Keep a few slots free at your busiest hour.'],
  quality: [
    'Repeat back what the customer asked for before you start.',
    'Check the result together before they pay.',
  ],
  price: ['Put a price list where people can see it.', 'Say the total before you start, extras included.'],
  clean: ['Clean where the customer can see you do it.', 'Give one person the job every hour.'],
  place: [
    'Sit where customers sit for ten minutes.',
    'Fix the cheapest thing first: a fan, a light, a chair.',
  ],
};
let chosen = null;

const most = (topics, verdict) => Object.entries(topics).sort((a, b) => b[1][verdict] - a[1][verdict])[0];

function change(now, before, days) {
  if (!before) return '';
  if (now === before) return ` Same as ${PERIOD[days]}.`;
  return ` ${now < before ? 'Down' : 'Up'} from ${before} in ${PERIOD[days]}.`;
}

function finding(data, days) {
  const held = data.held
    ? ` ${people(data.held)} sounded happy but may have a serious problem. Not counted until you check.`
    : '';
  if (!data.count && held) return ['Please check first', held.trim()];
  if (!data.count) return ['Nobody has talked yet', 'Print your code and keep it where people pay.'];
  const [bad, badCount] = most(data.topics, 'bad');
  const [good, goodCount] = most(data.topics, 'good');
  const total = `${data.mood.happy} of ${people(data.count)} left happy.${held}`;
  if (badCount.bad >= 2) {
    // Two periods are only comparable when both have enough reviews.
    const trend = data.before.count >= 5 ? change(badCount.bad, data.before.bad[bad], days) : '';
    return [
      FIX[bad],
      `${people(badCount.bad)} complained about ${TOPICS[bad].toLowerCase()}.${trend} ${total}`,
    ];
  }
  if (goodCount.good >= 2) return [LOVE[good], total];
  return ['Too early to call', `${total} A few more and a pattern will show.`];
}

function select(review) {
  chosen = review.id;
  $('#bubble').hidden = false;
  $('#bubble').replaceChildren(
    words(review),
    el('div', {className: 'meta'}, ...tags(review), el('span', {textContent: when(review.at)})),
  );
  for (const button of $('#crowd').children) button.setAttribute('aria-pressed', button.dataset.id == chosen);
}

// The newest reviews stand in the room, newest biggest. Tap one to read and hear it.
function drawRoom(data) {
  const crowd = data.reviews.filter(review => review.mood).slice(0, 26);
  $('#crowd').replaceChildren(
    ...crowd.map((review, i) => {
      const button = character(review, {
        onclick: event => {
          select(review);
          if (review.audio) play(review, event.currentTarget);
        },
      });
      button.dataset.id = review.id;
      button.style.width = `${Math.round(132 - 66 * Math.min(1, i / 16))}px`;
      button.setAttribute('aria-label', `${MOODS[review.mood]}: ${review.text || 'tapped a face'}`);
      return button;
    }),
  );
  const current = crowd.find(review => review.id === chosen) || crowd.find(review => review.text);
  if (current) select(current);
  else $('#bubble').hidden = true;
}

function bar(parts, total) {
  const box = el('div', {className: 'bar'});
  for (const [className, count, label] of parts) {
    if (!count) continue;
    const span = el('span', {
      className,
      textContent: count / total > (label.length > 5 ? 0.4 : 0.28) ? `${count} ${label}` : count,
      title: `${count} ${label}`,
    });
    span.style.width = `${(100 * count) / total}%`;
    box.append(span);
  }
  return box;
}

const row = (name, chart) => el('div', {className: 't'}, el('span', {textContent: name}), chart);
const quiet = text => el('p', {className: 'quiet', textContent: text});

function drawTopics(topics) {
  const used = Object.entries(topics)
    .filter(([, x]) => x.good + x.bad)
    .sort((a, b) => b[1].bad - a[1].bad || b[1].good - a[1].good);
  const top = Math.max(1, ...used.map(([, x]) => x.good + x.bad));
  $('#topics').replaceChildren(
    ...(used.length
      ? used.map(([topic, x]) =>
          row(
            TOPICS[topic],
            bar(
              [
                ['bad', x.bad, 'bad'],
                ['good', x.good, 'good'],
              ],
              top,
            ),
          ),
        )
      : [quiet('Topics show up once people mention them.')]),
  );
}

function drawChart(daily) {
  const top = Math.max(1, ...daily.map(day => day.happy + day.mixed + day.unhappy));
  $('#chart').replaceChildren(
    ...daily.map(day => {
      const column = el('div', {
        title: `${day.day}: ${day.happy} happy, ${day.mixed} mixed, ${day.unhappy} unhappy`,
      });
      for (const mood of ['unhappy', 'mixed', 'happy']) {
        if (!day[mood]) continue;
        const block = el('i', {className: mood});
        block.style.height = `${(90 * day[mood]) / top}%`;
        column.append(block);
      }
      return column;
    }),
  );
  const every = Math.ceil(daily.length / 7);
  $('#dates').replaceChildren(
    ...daily.map((day, i) => {
      const date = new Date(`${day.day}T12:00:00`);
      const label = every === 1 ? date.toLocaleDateString('en-IN', {weekday: 'short'}) : date.getDate();
      return el('span', {textContent: (daily.length - 1 - i) % every ? '' : label});
    }),
  );
  $('#chart').setAttribute(
    'aria-label',
    daily.map(d => `${d.day}: ${d.happy} happy, ${d.mixed} mixed, ${d.unhappy} unhappy`).join('. '),
  );
}

function drawCodes(codes) {
  const list = Object.entries(codes);
  $('#codebox').hidden = list.length < 2;
  $('#codes').replaceChildren(
    ...list.map(([name, x]) =>
      row(
        name,
        bar(
          [
            ['unhappy f', x.unhappy, 'unhappy'],
            ['mixed f', x.mixed, 'mixed'],
            ['happy f', x.happy, 'happy'],
          ],
          x.happy + x.mixed + x.unhappy,
        ),
      ),
    ),
  );
}

function drawFunnel(funnel) {
  if (!funnel.opened) return $('#funnel').replaceChildren(quiet('Nobody has scanned a code yet.'));
  const steps = [
    ['Scanned', funnel.opened],
    ['Sent their voice', funnel.voice],
    ['Tapped a face', funnel.sent - funnel.voice],
  ];
  const note = [
    funnel.dropped && `${people(funnel.dropped)} started talking and did not send it.`,
    funnel.refused && `${people(funnel.refused)} could not use the microphone and got faces instead.`,
    'Counted once per phone per day.',
  ]
    .filter(Boolean)
    .join(' ');
  $('#funnel').replaceChildren(
    ...steps.map(([name, n]) => row(name, bar([['dark', n, '']], funnel.opened))),
    quiet(note),
  );
}

/** Unhappy customers who can answer back, and how many of them said it was put right. */
function drawWon({cases, answered, sorted}) {
  $('#won').hidden = !cases;
  $('#wonhead').textContent = sorted ? `${people(sorted)} won back` : 'Nobody won back yet';
  $('#wonbars').replaceChildren(
    row('Unhappy', bar([['bad', cases, '']], cases)),
    row('You answered', bar([['dark', answered, '']], cases)),
    row('Said it is sorted', bar([['good', sorted, '']], cases)),
  );
}

export function drawHome(data, shop, changed) {
  const [title, text] = finding(data, $('#days').value);
  $('#finding').textContent = title;
  $('#sub').textContent = text;
  drawRoom(data);
  const options = {urgent: true, shop, changed};
  $('#calllist').replaceChildren(
    ...(data.needs.length
      ? data.needs.slice(0, 3).map(review => card(review, options))
      : [
          quiet(
            'Nothing right now. Serious complaints, call-back requests and clips that were hard to hear land here.',
          ),
        ]),
  );
  $('#more').hidden = data.needs.length < 4;
  $('#more summary').textContent = `See ${data.needs.length - 3} more`;
  $('#morelist').replaceChildren(...data.needs.slice(3).map(review => card(review, options)));
  $('#waiting').hidden = !data.waiting.length;
  $('#waiting summary').textContent = `Waiting for the customer (${data.waiting.length})`;
  $('#waitlist').replaceChildren(...data.waiting.map(review => card(review, options)));
  drawWon(data.won);
  $('#listen').hidden = !data.listen.length;
  $('#listen summary').textContent = `Unhappy this week, worth a listen (${data.listen.length})`;
  $('#listenlist').replaceChildren(...data.listen.map(review => card(review, options)));
  const [worst, count] = most(data.topics, 'bad');
  $('#tipbox').hidden = count.bad < 2;
  $('#fixhead').textContent = count.bad < 2 ? 'Fixed something?' : FIX[worst];
  $('#tips').replaceChildren(...TIPS[worst].map(textContent => el('li', {textContent})));
  if (count.bad >= 2 && document.activeElement !== $('#fixdid') && !$('#fixdid').value)
    $('#fixtopic').value = worst;
  drawTopics(data.topics);
  drawChart(data.daily);
  drawCodes(data.codes);
  drawFunnel(data.funnel);
}

function effect({before, since}) {
  const share = x => `${x.bad} of ${x.n}`;
  if (since.n < 5 || before.n < 5)
    return `${share(before)} complained in the 2 weeks before. Too few reviews since to compare.`;
  const drop = since.bad / since.n < before.bad / before.n;
  return `${share(before)} complained before, ${share(since)} since.${drop ? ' Going down.' : ' Not better yet.'}`;
}

export async function drawFixes() {
  const fixes = await api('/fixes');
  $('#fixes').replaceChildren(
    ...fixes.map(fix =>
      el(
        'div',
        {className: 'f1'},
        el('span', {}, `${TOPICS[fix.topic]}: ${fix.did}`, el('small', {textContent: effect(fix)})),
        el('button', {
          className: 'plain',
          textContent: 'Remove',
          onclick: async () => {
            await api(`/fixes/${fix.id}`, 'DELETE');
            await drawFixes();
          },
        }),
      ),
    ),
  );
}

export function setUpFixes() {
  $('#fixtopic').append(
    ...Object.entries(TOPICS).map(([value, textContent]) => el('option', {value, textContent})),
  );
  $('#fixform').onsubmit = async event => {
    event.preventDefault();
    try {
      await api('/fixes', 'POST', {topic: $('#fixtopic').value, did: $('#fixdid').value});
      $('#fixdid').value = '';
      await drawFixes();
    } catch (error) {
      alert(error.message);
    }
  };
}
