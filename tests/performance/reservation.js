// Concurrencia: muchos usuarios virtuales piden LA MISMA silla al mismo tiempo.
// Resultado esperado: como máximo una reserva 201; el resto 409 (silla bloqueada en Redis).
//
//   k6 run tests/performance/reservation.js
//   k6 run -e BASE_URL=http://localhost:8001 tests/performance/reservation.js
//   k6 run -e SEAT=NORTE-2-10 tests/performance/reservation.js
//
// El límite de solicitudes (RATE_LIMIT_REQUESTS=100 por minuto, por IP y ruta) responde 429
// cuando se supera; esas respuestas se cuentan aparte en `rate_limited`. Para medir solo
// la concurrencia, sube RATE_LIMIT_REQUESTS en .env y reinicia la API.
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';

export const options = {
  vus: 20,
  duration: '30s',
  thresholds: {
    reservations_created: ['count<=1'],
    unexpected_status: ['count==0'],
  },
};

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';
const SHOW = __ENV.SHOW || 'fn_rock_01';
const SEAT = __ENV.SEAT || 'NORTE-3-50';
const SECTION = SEAT.split('-')[0];

const created = new Counter('reservations_created');
const conflicts = new Counter('seat_conflicts');
const rateLimited = new Counter('rate_limited');
const unexpected = new Counter('unexpected_status');

export function setup() {
  const response = http.post(`${BASE_URL}/api/v1/auth/login`, JSON.stringify({
    correo: 'admin@ticketflow.com',
    contrasena: 'Admin123!',
  }), { headers: { 'Content-Type': 'application/json' } });
  check(response, { 'login 200': (r) => r.status === 200 });
  return { token: response.json('access_token') };
}

export default function (data) {
  const headers = {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${data.token}`,
  };
  const body = JSON.stringify({
    funcionId: SHOW,
    items: [{ seccion: SECTION, silla: SEAT, cantidad: 1 }],
  });

  const response = http.post(`${BASE_URL}/api/v1/reservations`, body, { headers });
  if (response.status === 201) created.add(1);
  else if (response.status === 409) conflicts.add(1);
  else if (response.status === 429) rateLimited.add(1);
  else unexpected.add(1);

  check(response, {
    '201, 409 o 429': (r) => [201, 409, 429].includes(r.status),
  });
  sleep(0.1);
}
