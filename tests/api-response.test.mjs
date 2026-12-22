import assert from 'node:assert/strict';
import test from 'node:test';
import { request } from '../web/dist/api.js';

test('non-JSON HTTP errors report status rather than a JSON parsing error', async t => {
    t.mock.method(globalThis, 'fetch', async () => new Response('<h1>Offline</h1>', { status: 503 }));
    await assert.rejects(request('native', {}), { message: 'Local engine request failed (HTTP 503)' });
});

test('JSON errors still surface the engine explanation', async t => {
    t.mock.method(globalThis, 'fetch', async () => Response.json({ error: 'Input not understood' }, { status: 400 }));
    await assert.rejects(request('assessment', {}), { message: 'Input not understood' });
});

test('successful status without JSON reports an invalid engine response', async t => {
    t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 204 }));
    await assert.rejects(request('native', {}), { message: 'Local engine returned an invalid response' });
});

test('successful JSON responses and response-read aborts keep their meaning', async t => {
    const aborted = new DOMException('Read canceled', 'AbortError');
    const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json({ version: 1 }));
    assert.deepEqual(await request('native', {}), { version: 1 });
    fetch.mock.mockImplementation(async () => ({ json: async () => { throw aborted; } }));
    await assert.rejects(request('native', {}), error => error === aborted);
});

test('successful JSON scalars are not usable engine results', async t => {
    const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json(null));
    for (const value of [null, false, 10, 'not an engine result']) {
        fetch.mock.mockImplementation(async () => Response.json(value));
        await assert.rejects(request('native', {}), { message: 'Local engine returned an invalid response' });
    }
    // The native duplicate-record endpoint legitimately returns an array.
    fetch.mock.mockImplementation(async () => Response.json([]));
    assert.deepEqual(await request('native', {}), []);
});
