import http from 'k6/http';
import { check, sleep } from 'k6';
import { SharedArray } from 'k6/data';
import { Trend } from 'k6/metrics';

const data = new SharedArray('bench_data', () => [JSON.parse(open('./bench_data.json'))]);
const users = data[0].users;
const searchTerms = data[0].search_terms;

const listDuration = new Trend('op_list_words_duration', true);
const searchDuration = new Trend('op_search_trgm_duration', true);
const dueDuration = new Trend('op_due_words_duration', true);
const reviewDuration = new Trend('op_review_word_duration', true);

const BASE_URL = __ENV.BASE_URL || 'http://nginx';
const VUS = Number(__ENV.VUS || 5);
const DURATION = __ENV.DURATION || '20s';
const RATINGS = ['again', 'good', 'easy'];

export const options = { vus: VUS, duration: DURATION };

export default function () {
  const user = users[(__VU - 1) % users.length];
  const authHeaders = { Authorization: `Bearer ${user.access_token}`, 'Content-Type': 'application/json' };
  const roll = Math.random();
  if (roll < 0.35) {
    const res = http.get(`${BASE_URL}/api/v1/words?limit=20&offset=0`, { headers: authHeaders, tags: { op: 'list_words' } });
    listDuration.add(res.timings.duration);
    check(res, { 'list_words 200': (r) => r.status === 200 });
  } else if (roll < 0.60) {
    const term = searchTerms[(__ITER + __VU) % searchTerms.length];
    const res = http.get(`${BASE_URL}/api/v1/words?q=${term}&limit=20`, { headers: authHeaders, tags: { op: 'search_trgm' } });
    searchDuration.add(res.timings.duration);
    check(res, { 'search_trgm 200': (r) => r.status === 200 });
  } else if (roll < 0.80) {
    const res = http.get(`${BASE_URL}/api/v1/words/due?limit=20`, { headers: authHeaders, tags: { op: 'due_words' } });
    dueDuration.add(res.timings.duration);
    check(res, { 'due_words 200': (r) => r.status === 200 });
  } else {
    const wordId = user.word_ids[__ITER % user.word_ids.length];
    const rating = RATINGS[__ITER % RATINGS.length];
    const res = http.post(`${BASE_URL}/api/v1/words/${wordId}/review`, JSON.stringify({ rating }), { headers: authHeaders, tags: { op: 'review_word' } });
    reviewDuration.add(res.timings.duration);
    check(res, { 'review_word 200': (r) => r.status === 200 });
  }
  sleep(0.02);
}
