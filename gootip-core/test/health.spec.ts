import type { AddressInfo } from 'node:net';

import type { INestApplication } from '@nestjs/common';
import { DataSource } from 'typeorm';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

import { createApp } from '../src/app.js';
import { createDatabaseOptions } from '../src/config/database/database.config.js';
import { assertCoreTestDatabase } from './local-postgres.js';

assertCoreTestDatabase();

let app: INestApplication;
let baseUrl: string;
let historyBeforeStartup: string | null;
const TEST_RUNTIME_USER = 'test_core_runtime';

beforeAll(async () => {
  const probe = new DataSource(createDatabaseOptions());
  await probe.initialize();
  try {
    const [row] = await probe.query(
      "SELECT to_regclass('core.typeorm_migrations') AS history",
    );
    historyBeforeStartup = row.history;
  } finally {
    await probe.destroy();
  }

  app = await createApp({ allowLocalCms: true });
  await app.listen(0);

  const address = app.getHttpServer().address() as AddressInfo | null;
  if (address === null) {
    throw new Error('The test server did not expose an address.');
  }

  baseUrl = `http://127.0.0.1:${address.port}`;
});

afterAll(async () => {
  await app.close();
});

describe('local HTTP server', () => {
  it('answers GET /api/health with 200 and the health payload', async () => {
    const response = await fetch(`${baseUrl}/api/health`);

    expect(response.status).toBe(200);
    expect(await response.text()).toBe('{"status":"ok"}');
  });

  it('answers an unknown route with 404', async () => {
    const response = await fetch(`${baseUrl}/api/unknown`);

    expect(response.status).toBe(404);
  });

  it('allows CMS reads and write preflights from the local CMS origin', async () => {
    const origin = 'http://cms.gootip.localhost:5173';
    const read = await fetch(`${baseUrl}/api/health`, {
      headers: { Origin: origin },
    });
    expect(read.headers.get('access-control-allow-origin')).toBe(origin);

    const preflight = await fetch(`${baseUrl}/api/categories`, {
      method: 'OPTIONS',
      headers: {
        Origin: origin,
        'Access-Control-Request-Method': 'POST',
        'Access-Control-Request-Headers': 'authorization,content-type',
      },
    });
    expect(preflight.status).toBe(204);
    expect(preflight.headers.get('access-control-allow-origin')).toBe(origin);
    expect(
      preflight.headers.get('access-control-allow-methods')?.split(','),
    ).toContain('POST');
    expect(
      preflight.headers
        .get('access-control-allow-headers')
        ?.toLowerCase()
        .split(','),
    ).toEqual(expect.arrayContaining(['authorization', 'content-type']));

    const otherOrigin = await fetch(`${baseUrl}/api/health`, {
      headers: { Origin: 'http://other.gootip.localhost:5173' },
    });
    expect(otherOrigin.headers.get('access-control-allow-origin')).toBeNull();
  });

  it('does not create migration history on startup and releases its pool on close', async () => {
    const dataSource = app.get(DataSource);
    expect(
      await dataSource.query(
        `SELECT current_user AS username,
                has_schema_privilege(current_user, 'core', 'CREATE') AS can_create,
                to_regclass('core.typeorm_migrations') AS history`,
      ),
    ).toEqual([
      {
        username: TEST_RUNTIME_USER,
        can_create: false,
        history: historyBeforeStartup,
      },
    ]);

    await app.close();
    expect(dataSource.isInitialized).toBe(false);
  });
});
