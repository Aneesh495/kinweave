export async function request<T>(kind: 'native' | 'assessment', value: object, signal?: AbortSignal): Promise<T> {
    const response = await fetch('/api/' + kind, {
        method: 'POST', signal, headers: { 'Content-Type': 'application/json', 'X-Kinweave': '1' }, body: JSON.stringify(value),
        cache: 'no-store',
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data?.error === 'string' ? data.error : 'Local engine request failed');
    return data as T;
}
