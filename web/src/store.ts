import type { Tree } from './types.js';

export interface Revision { description: string; at: string; tree: Tree }
export interface Workspace { schema: 2; version: string; demo: boolean; history: Revision[]; cursor: number }
const MAX_HISTORY = 100;
const MAX_HISTORY_BYTES = 28 * 1024 * 1024;
const MUTATION_ERROR = 'This tree changed in another tab. Reload before editing.';

function open(): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
        const request = indexedDB.open('kinweave-local', 2);
        request.onupgradeneeded = () => {
            if (!request.result.objectStoreNames.contains('workspace')) request.result.createObjectStore('workspace');
        };
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
        request.onblocked = () => reject(new Error('Close other Kinweave tabs to unlock storage.'));
    });
}

function usable(value: unknown): value is Workspace {
    const candidate = value as Workspace | undefined;
    return candidate?.schema === 2 && typeof candidate.version === 'string' &&
        typeof candidate.demo === 'boolean' && Array.isArray(candidate.history) &&
        candidate.cursor >= 0 && candidate.cursor < candidate.history.length && Number.isInteger(candidate.cursor) &&
        candidate.history.every(item => typeof item?.description === 'string' && item.tree?.schema === 1);
}

export function seed(tree: Tree, demo: boolean): Workspace {
    return { schema: 2, version: crypto.randomUUID(), demo, cursor: 0,
        history: [{ description: demo ? 'Opened synthetic example' : 'Created private workspace', at: new Date().toISOString(), tree }] };
}

export async function stored(key: string): Promise<Workspace | null> {
    const db = await open();
    try {
        return await new Promise((resolve, reject) => {
            const request = db.transaction('workspace').objectStore('workspace').get(key);
            request.onsuccess = () => {
                if (request.result == null) resolve(null);
                else if (usable(request.result) || (request.result.schema === 1 && Array.isArray(request.result.people))) {
                    if (usable(request.result)) resolve(request.result);
                    else resolve(seed(request.result as Tree, key === 'demo'));
                } else reject(new Error('Workspace storage is damaged. Restore from a verified backup.'));
            };
            request.onerror = () => reject(request.error);
        });
    } finally {
        db.close();
    }
}

export async function save(key: string, workspace: Workspace | null, expected: string | null): Promise<void> {
    if (workspace && new TextEncoder().encode(JSON.stringify(workspace)).length > MAX_HISTORY_BYTES) {
        throw new Error('The local revision budget is full. Export a backup before starting a fresh workspace.');
    }
    const db = await open();
    try {
        await new Promise<void>((resolve, reject) => {
            const transaction = db.transaction('workspace', 'readwrite');
            const table = transaction.objectStore('workspace');
            const current = table.get(key);
            let conflict = false;
            current.onsuccess = () => {
                const version = current.result?.version ?? null;
                if (version !== expected) {
                    conflict = true;
                    transaction.abort();
                } else if (workspace) table.put(workspace, key);
                else table.delete(key);
            };
            transaction.oncomplete = () => resolve();
            transaction.onabort = () => reject(new Error(conflict ? MUTATION_ERROR : 'Local storage could not complete the write.'));
        });
    } finally {
        db.close();
    }
}

export function edit(workspace: Workspace, tree: Tree, description: string): Workspace {
    const history = workspace.history.slice(0, workspace.cursor + 1);
    if (history.length >= MAX_HISTORY) throw new Error('The revision budget is full. Export your tree to start a fresh workspace.');
    history.push({ tree, description, at: new Date().toISOString() });
    return { ...workspace, history, cursor: history.length - 1, version: crypto.randomUUID() };
}
