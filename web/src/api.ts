export async function request<T>(kind: 'native' | 'assessment', value: object, signal?: AbortSignal): Promise<T> {
    const response = await fetch('/api/' + kind, {
        method: 'POST', signal, headers: { 'Content-Type': 'application/json', 'X-Kinweave': '1' }, body: JSON.stringify(value),
        cache: 'no-store',
    });
    const fallback = `Local engine request failed (HTTP ${response.status})`;
    let data: unknown;
    try {
        data = await response.json();
    } catch (error) {
        if (!(error instanceof SyntaxError)) throw error;
        throw new Error(response.ok ? 'Local engine returned an invalid response' : fallback);
    }
    if (!response.ok) {
        const message = data && typeof data === 'object' && 'error' in data ? data.error : null;
        throw new Error(typeof message === 'string' ? message : fallback);
    }
    if (data === null || typeof data !== 'object') {
        throw new Error('Local engine returned an invalid response');
    }
    return data as T;
}
