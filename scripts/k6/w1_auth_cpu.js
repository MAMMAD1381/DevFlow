import http from 'k6/http';
import { check, sleep } from 'k6';
import { SharedArray } from 'k6/data';
import { Trend } from 'k6/metrics';

const data = new SharedArray('bench_users', () => [JSON.parse(open('./bench_data.json'))]);
const users = data[0].users;

const loginDuration = new Trend('auth_login_duration', true);
const signupDuration = new Trend('auth_signup_duration', true);

const BASE_URL = __ENV.BASE_URL || 'http://nginx';
const VUS = Number(__ENV.VUS || 5);
const DURATION = __ENV.DURATION || '20s';
const SIGNUP_RATIO = Number(__ENV.SIGNUP_RATIO || 0.2);

export const options = { vus: VUS, duration: DURATION, noConnectionReuse: false };

export default function () {
  const headers = { 'Content-Type': 'application/json' };
  if (Math.random() < SIGNUP_RATIO) {
    const uid = `k6_${__VU}_${__ITER}_${Date.now()}`;
    const res = http.post(
      `${BASE_URL}/api/v1/auth/signup`,
      JSON.stringify({ email: `${uid}@example.com`, username: uid, password: 'BenchPassword123!' }),
      { headers, tags: { endpoint: 'signup' } },
    );
    signupDuration.add(res.timings.duration);
    check(res, { 'signup status 200': (r) => r.status === 200 });
  } else {
    const user = users[(__VU + __ITER) % users.length];
    const res = http.post(
      `${BASE_URL}/api/v1/auth/login`,
      JSON.stringify({ email: user.email, password: user.password }),
      { headers, tags: { endpoint: 'login' } },
    );
    loginDuration.add(res.timings.duration);
    check(res, { 'login status 200': (r) => r.status === 200 });
  }
  sleep(0.02);
}
