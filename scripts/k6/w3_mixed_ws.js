import http from 'k6/http';
import ws from 'k6/ws';
import { check, sleep } from 'k6';
import { SharedArray } from 'k6/data';
import { Counter, Rate, Trend } from 'k6/metrics';

const data = new SharedArray('bench_data', () => [JSON.parse(open('./bench_data.json'))]);
const users = data[0].users;

const wsConnectedRate = new Rate('ws_connected_ok');
const wsPushCounter = new Counter('ws_notifications_received');
const wsErrorCounter = new Counter('ws_errors');
const apiReviewDuration = new Trend('mixed_review_duration', true);
const apiLoginDuration = new Trend('mixed_login_duration', true);

const BASE_URL = __ENV.BASE_URL || 'http://nginx';
const WS_URL = __ENV.WS_URL || 'ws://nginx/ws/notifications';
const WS_VUS = Number(__ENV.WS_VUS || 30);
const API_VUS = Number(__ENV.API_VUS || 20);
const TOTAL_SECONDS = Number(__ENV.DURATION_SEC || 35);

export const options = {
  scenarios: {
    ws_subscribers: { executor: 'constant-vus', exec: 'wsSubscriber', vus: WS_VUS, duration: `${TOTAL_SECONDS}s` },
    api_learners: { executor: 'constant-vus', exec: 'apiLearner', vus: API_VUS, startTime: '3s', duration: `${Math.max(10, TOTAL_SECONDS - 5)}s` },
  },
};

export function wsSubscriber() {
  const user = users[(__VU - 1) % users.length];
  let authenticated = false;
  const holdMs = Math.max(5000, (TOTAL_SECONDS - 3) * 1000);
  const res = ws.connect(WS_URL, null, function (socket) {
    socket.on('open', function () {
      authenticated = true;
      wsConnectedRate.add(1);
      socket.send(JSON.stringify({ type: 'auth', token: user.access_token }));
    });
    socket.on('message', function (raw) {
      try {
        const msg = JSON.parse(raw);
        if (msg.type === 'ping') { socket.send(JSON.stringify({ type: 'pong' })); }
        else if (msg.type === 'login_email' || msg.type === 'welcome_email') { wsPushCounter.add(1); }
      } catch (_err) { wsErrorCounter.add(1); }
    });
    socket.on('error', function () { wsErrorCounter.add(1); });
    socket.setTimeout(function () { socket.close(); }, holdMs);
  });
  if (!authenticated) { wsConnectedRate.add(0); }
  check(res, { 'ws upgrade 101': (r) => r && r.status === 101 });
}

export function apiLearner() {
  const activeWsUsers = Math.min(WS_VUS, users.length);
  const user = users[(__VU + __ITER) % activeWsUsers];
  const headers = { Authorization: `Bearer ${user.access_token}`, 'Content-Type': 'application/json' };
  if (__ITER % 10 === 0) {
    const lr = http.post(`${BASE_URL}/api/v1/auth/login`, JSON.stringify({ email: user.email, password: user.password }), {
      headers: { 'Content-Type': 'application/json' }, tags: { op: 'mixed_login' },
    });
    apiLoginDuration.add(lr.timings.duration);
    check(lr, { 'mixed login 200': (r) => r.status === 200 });
  } else if (__ITER % 2 === 0) {
    const wordId = user.word_ids[__ITER % user.word_ids.length];
    const rr = http.post(`${BASE_URL}/api/v1/words/${wordId}/review`, JSON.stringify({ rating: 'good' }), { headers, tags: { op: 'mixed_review' } });
    apiReviewDuration.add(rr.timings.duration);
    check(rr, { 'mixed review 200': (r) => r.status === 200 });
  } else {
    const wr = http.get(`${BASE_URL}/api/v1/words?limit=20`, { headers, tags: { op: 'mixed_words' } });
    check(wr, { 'mixed words 200': (r) => r.status === 200 });
  }
  sleep(0.05);
}
