import {Blob5} from './blob.js';

const code = location.pathname.split('/')[2];
const $ = selector => document.querySelector(selector);
$('img').src = `/qr/${code}.svg${location.search.includes('web=1') ? '?web=1' : ''}`;
$('#b').innerHTML = Blob5.svg('happy', '7899877898778998778987789987', 1);
$('button').onclick = () => print();

// The preview flag keeps the owner's own look at the poster out of the scan count.
const answer = await fetch(`/api/r/${code}?preview=1`).then(response => response.json());
const question = answer.question || 'Kaisa raha?';
$('h1').textContent = question;
$('h1').className = question.length > 14 ? 'long' : '';
$('footer b').textContent = answer.shop || '';
