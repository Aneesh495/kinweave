import { request } from './api.js';
import { draw } from './diagram.js';
import { button, download, element, option, record, required } from './dom.js';
import { Review } from './evidence.js';
import { dismiss, field, form, personChoice, show } from './forms.js';
import { describe, factEditor, linkEditor, personEditor, unionEditor } from './records.js';
import { pairView } from './relationship.js';
import { backup, decodedBackup, edit, MAX_HISTORY_BYTES, nextIndex, parentIndex, save, seed, stored } from './store.js';
import type { Workspace } from './store.js';
import type { Cases, Coefficient, Link, Mode, Pair, Tree } from './types.js';

const demoFile = '/demo.json';
const EMPTY: Tree = { schema: 1, title: 'My family', people: [], links: [], facts: [], unions: [] };
const tabs = ['tree', 'people', 'evidence', 'history'] as const;
type Tab = typeof tabs[number];
const left = required('left', 'select');
const right = required('right', 'select');
const projection = required('mode', 'select');
const graph = required('graph', 'div');
const wrap = required('graph-wrap', 'div');
const results = required('pair-results', 'div');
const notice = required('notice', 'div');
const review = new Review();
let workspace: Workspace;
let persisted: string | null = null;
let mode: Mode = 'biological';
let panel: Tab = 'tree';
let layout: { tree: Tree; mode: Mode; generations: Record<string, number> } | null = null;
let work: AbortController | undefined;
let visiblePair: Pair | null = null;
let zoom = 1;
let saving = false;
let currentFilter = '';
let recordsPage = 0;
const tree = (): Tree => workspace.history[workspace.cursor]!.tree;
const key = () => workspace.demo ? 'demo' : 'private';
const name = (id: string) => tree().people.find(p => p.id === id)?.name ?? 'Unknown person';

function alert(message: string, error = false): void {
    notice.textContent = message;
    notice.classList.toggle('error', error);
    notice.hidden = !message;
}
const errorText = (error: unknown) => error instanceof Error ? error.message : 'Unable to complete the operation.';
function safeguard(action: () => Promise<void>): void {
    void action().catch(error => alert(errorText(error), true));
}

async function initialDemo(): Promise<Tree> {
    const response = await fetch(demoFile, { cache: 'no-store' });
    if (!response.ok) throw new Error('The synthetic demo could not be loaded.');
    return response.json() as Promise<Tree>;
}
async function activate(demo: boolean): Promise<void> {
    const state = await stored(demo ? 'demo' : 'private');
    workspace = state ?? seed(demo ? await initialDemo() : structuredClone(EMPTY), demo);
    persisted = state?.version ?? null;
    sessionStorage.setItem('kinweave-view', demo ? 'demo' : 'private');
    left.value = '';
    right.value = '';
    currentFilter = '';
    recordsPage = 0;
    work?.abort();
    visiblePair = null;
    layout = null;
    renderWorkspace();
    resetReview();
    navigate('tree');
    await updateGraph();
}

function renderWorkspace(): void {
    const doc = tree();
    required('save-indicator', 'span').textContent = persisted ? 'Saved on this device' : (workspace.demo ? 'Sample data' : 'Local draft');
    required('workspace-title', 'h1').textContent = doc.title;
    required('top-title', 'strong').textContent = doc.title;
    required('workspace-type', 'span').textContent = workspace.demo ? 'Synthetic example' : 'Private tree';
    const total = doc.people.length;
    const disputed = (doc.links ?? []).filter(link => link.status === 'disputed').length;
    required('workspace-summary', 'p').textContent = `${total} ${total === 1 ? 'person' : 'people'} · ${doc.links?.length ?? 0} parent links · ${disputed} disputed`;
    const oldLeft = left.value;
    const oldRight = right.value;
    left.replaceChildren();
    right.replaceChildren();
    const people = [...doc.people].sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
    for (const person of people) {
        option(left, person.id, person.name);
        option(right, person.id, person.name);
    }
    left.value = people.find(person => person.id === (oldLeft || (workspace.demo ? 'juniper' : '')))?.id ?? people[0]?.id ?? '';
    right.value = people.find(person => person.id === (oldRight || (workspace.demo ? 'elodie' : '')))?.id ?? people[1]?.id ?? left.value;
    left.disabled = right.disabled = !total;
    if (panel === 'people') renderRecords();
    if (panel === 'history') renderHistory();
}

function renderDiagram(): void {
    if (workspace && panel === 'tree') draw(graph, tree(), layout?.generations ?? {}, visiblePair, mode, zoom, wrap.clientWidth,
        id => personEditor(tree(), commit, tree().people.find(person => person.id === id)));
}
async function updateGraph(reuseIndex = false): Promise<void> {
    work?.abort();
    const current = new AbortController();
    work = current;
    const doc = tree();
    const a = left.value;
    const b = right.value;
    const view = mode;
    visiblePair = null;
    results.setAttribute('aria-busy', 'true');
    try {
        const savedLayout = reuseIndex && layout?.tree === doc && layout.mode === view ? layout : null;
        const projected = savedLayout ?? await request<{ generations: Record<string, number> }>('native',
            { op: 'inspect', tree: doc, mode: view }, current.signal);
        if (current.signal.aborted) return;
        layout = { tree: doc, mode: view, generations: projected.generations };
        renderDiagram();
        if (!a || !b) {
            results.replaceChildren(element('p', 'Add or import people to compare their relationship.', 'annotation'));
            return;
        }
        const pair = await request<Pair>('native', { op: 'pair', tree: doc, mode: view, left: a, right: b }, current.signal);
        if (current.signal.aborted) return;
        visiblePair = pair;
        review.setPaths(pair);
        if (panel === 'evidence') void review.refresh();
        renderDiagram();
        pairView(results, pair, null, name, () => navigate('evidence'), () => safeguard(alternativeDialog));
        if (view === 'biological') {
            const coefficient = await request<Coefficient>('native', { op: 'kinship', tree: doc, left: a, right: b }, current.signal).catch(() => null);
            if (!current.signal.aborted && coefficient) pairView(results, pair, coefficient, name, () => navigate('evidence'), () => safeguard(alternativeDialog));
        }
    } catch (error) {
        if (!current.signal.aborted) {
            alert(errorText(error), true);
            results.replaceChildren(element('p', 'Relationship could not be evaluated.', 'annotation'));
        }
    } finally {
        if (!current.signal.aborted) results.removeAttribute('aria-busy');
    }
}

function navigate(next: Tab): void {
    panel = next;
    for (const tab of tabs) document.getElementById('panel-' + tab)!.hidden = tab !== next;
    document.querySelectorAll<HTMLButtonElement>('.nav-button[data-panel]').forEach(control => {
        control.classList.toggle('active', control.dataset.panel === next);
        if (control.dataset.panel === next) control.setAttribute('aria-current', 'page');
        else control.removeAttribute('aria-current');
    });
    if (next === 'tree') renderDiagram();
    else if (next === 'people') renderRecords();
    else if (next === 'history') renderHistory();
    else void review.refresh();
}
function resetReview(): void {
    review.reset(left.value && right.value ? name(left.value) + ' and ' + name(right.value) : '');
    if (panel === 'evidence') void review.refresh();
}

async function commit(doc: Tree, description: string, signal: AbortSignal): Promise<void> {
    if (saving) throw new Error('Finish the current local write first.');
    saving = true;
    try {
        await request('native', { op: 'inspect', tree: doc, mode }, signal);
        signal.throwIfAborted();
        const next = edit(workspace, doc, description);
        await save(key(), next, persisted);
        workspace = next;
        persisted = next.version;
        renderWorkspace();
        resetReview();
        alert(description + '. Saved on this device.');
        await updateGraph();
    } finally {
        saving = false;
    }
}

function renderRecords(): void {
    const target = required('records', 'div');
    const doc = tree();
    const search = element('input');
    search.type = 'search';
    search.placeholder = 'Find a local person';
    search.setAttribute('aria-label', 'Filter local records');
    search.value = currentFilter;
    const title = button('Rename tree', () => {
        const value = field('Tree title', tree().title, 160, true);
        show('Rename tree', form([value.row], 'Save title',
            signal => commit({ ...tree(), title: value.input.value.trim() }, 'Renamed tree', signal)));
    });
    const controls = element('div', undefined, 'inline-tools');
    controls.append(search, button('Find duplicate candidates', () => safeguard(duplicateDialog)), title);
    const table = element('div', undefined, 'record-list');
    function list() {
        const filter = search.value.toLocaleLowerCase().trim();
        currentFilter = filter;
        const people = new Map(doc.people.map(p => [p.id, p.name]));
        const included = (...values: string[]) => values.join(' ').toLocaleLowerCase().includes(filter);
        const host: Array<{ group: string; render: () => HTMLElement }> = [];
        for (const p of doc.people) if (included(p.name, ...(p.aliases ?? []))) host.push({ group: 'People', render: () =>
            record(p.name, [p.birth, p.place, describe(p.provenance)].filter(Boolean).join(' · '), button('Edit person', () => personEditor(doc, commit, p))) });
        for (const link of doc.links ?? []) {
            const label = (people.get(link.child) ?? '') + ' → ' + (people.get(link.parent) ?? '');
            if (included(label, link.kind, link.status ?? 'accepted', link.provenance?.source ?? '')) host.push({ group: 'Parent links', render: () =>
                record(label, [link.kind, link.status ?? 'accepted', describe(link.provenance)].join(' · '), button('Edit parent link', () => linkEditor(doc, commit, link))) });
        }
        for (const union of doc.unions ?? []) {
            const label = (people.get(union.left) ?? '') + ' & ' + (people.get(union.right) ?? '');
            if (included(label)) host.push({ group: 'Unions', render: () =>
                record(label, [union.date, union.status ?? 'accepted', describe(union.provenance)].filter(Boolean).join(' · '), button('Edit union', () => unionEditor(doc, commit, union))) });
        }
        for (const fact of doc.facts ?? []) {
            const label = (people.get(fact.person) ?? '') + ' · ' + fact.label;
            if (included(label, fact.value)) host.push({ group: 'Observations', render: () =>
                record(label, [fact.date, fact.value, describe(fact.provenance)].filter(Boolean).join(' · '), button('Edit fact', () => factEditor(doc, commit, fact))) });
        }
        if (!host.length) { table.replaceChildren(element('p', 'No matching records.', 'annotation')); return; }
        const take = 80;
        const pages = Math.ceil(host.length / take);
        recordsPage = Math.min(recordsPage, pages - 1);
        const rows = host.slice(recordsPage * take, (recordsPage + 1) * take);
        const nodes: HTMLElement[] = [];
        let lastGroup = '';
        for (const row of rows) {
            if (row.group !== lastGroup) nodes.push(element('h3', row.group, 'record-section'));
            nodes.push(row.render());
            lastGroup = row.group;
        }
        if (pages > 1) {
            const paging = element('div', undefined, 'row-actions');
            const previous = button('Previous page', () => { recordsPage--; list(); });
            const next = button('Next page', () => { recordsPage++; list(); });
            previous.disabled = recordsPage === 0;
            next.disabled = recordsPage + 1 >= pages;
            paging.append(previous, element('span', `Page ${recordsPage + 1} of ${pages}`, 'annotation'), next);
            nodes.push(paging);
        }
        table.replaceChildren(...nodes);
    }
    search.addEventListener('input', () => { recordsPage = 0; list(); });
    target.replaceChildren(controls, table);
    list();
}

async function alternativeDialog(): Promise<void> {
    const doc = tree();
    const query = { mode, left: left.value, right: right.value };
    const cases = await request<Cases>('native', { op: 'scenarios', tree: doc, ...query });
    if (doc !== tree() || query.mode !== mode || query.left !== left.value || query.right !== right.value) return;
    const content = element('div', undefined, 'dialog-stack');
    if (cases.truncated) content.append(element('p', `Showing a bounded sample of ${cases.attempted} attempts. Other valid combinations may exist.`, 'annotation'));
    const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 4 });
    const range = cases.kinshipRange;
    if (range) {
        const magnitude = range.minimumPhi === range.maximumPhi ? percent.format(range.minimumPhi)
            : percent.format(range.minimumPhi) + ' to ' + percent.format(range.maximumPhi);
        const name = range.exactForDeclaredAlternatives ? 'Kinship range across declared alternatives' : 'Observed kinship range';
        const detail = `${magnitude} across ${range.evaluatedDistinctCases} evaluated scenarios. Unknown parent slots are unrelated founders.`;
        content.append(record(name, detail));
    }
    {
        if (cases.invalidCases) content.append(element('p', `${cases.invalidCases} attempts violated pedigree rules.`, 'annotation'));
        for (const scenario of cases.cases) {
            const labels = scenario.assumed.flatMap(id => {
                const edge = doc.links?.find(link => link.id === id);
                return edge ? [name(edge.parent) + ' → ' + name(edge.child)] : [];
            });
            const coefficient = scenario.kinshipPhi === null ? '' : ` · φ ${percent.format(scenario.kinshipPhi)}`;
            const summary = scenario.relationships.join(' · ') + coefficient + (scenario.pathSearchTruncated ? ' · partial search' : '') +
                (cases.method === 'boundedSample' && scenario.occurrences > 1 ? ` · ${scenario.occurrences} sampled occurrences` : '');
            content.append(record(labels.join(', ') || 'Accepted records only', summary));
        }
    }
    for (const link of (doc.links ?? []).filter(link => link.status === 'disputed').slice(0, 50)) {
        const item = element('div', undefined, 'row-actions');
        item.append(button('Edit disputed link', () => linkEditor(doc, commit, link)));
        if (link.alternative && link.kind !== 'unspecified') {
            item.append(button('Resolve alternative', () => resolveAlternative(doc, link)));
        }
        content.append(record(name(link.parent) + ' → ' + name(link.child), describe(link.provenance), item));
    }
    show('Disputed parentage', content);
}

function resolveAlternative(doc: Tree, link: Link): void {
    const rejected = (doc.links ?? []).filter(candidate =>
        candidate.id !== link.id && candidate.status === 'disputed' && candidate.alternative === link.alternative);
    const explanation = rejected.length
        ? `${rejected.map(candidate => name(candidate.parent)).join(', ')} will be marked rejected in this revision. Their original records stay in history.`
        : 'This assumption becomes an accepted parent claim in the new revision.';
    show('Resolve parent alternative',
        element('p', `Accept ${name(link.parent)} as ${name(link.child)}’s ${link.kind} parent?`, 'annotation'),
        element('p', explanation, 'annotation'),
        form([], 'Confirm accepted parent claim', async signal => {
            if (doc !== tree()) throw new Error('The tree changed while this review was open.');
            const resolved = await request<Tree>('native', { op: 'resolveAlternative', tree: doc, chosen: link.id }, signal);
            await commit(resolved, 'Resolved parent alternative', signal);
        }));
}

async function duplicateDialog(): Promise<void> {
    const doc = tree();
    const candidates = await request<Array<{ left: string; right: string; sameBirthText: boolean }>>('native', { op: 'duplicates', tree: doc });
    if (doc !== tree()) return;
    const rows = candidates.map(pair => record(name(pair.left) + ' & ' + name(pair.right),
        pair.sameBirthText ? 'Matching name or alias and birth text' : 'Matching name or alias',
        button('Preview merge', () => safeguard(() => previewMerge(doc, pair.left, pair.right)))));
    const keep = personChoice('Person to keep', doc.people);
    const retire = personChoice('Person to merge', doc.people, doc.people[1]?.id);
    const manual = form([keep.row, retire.row], 'Preview selected merge', async () => {
        const kept = keep.input.value;
        const removed = retire.input.value;
        await previewMerge(doc, kept, removed);
    });
    show('Duplicate candidates', ...(rows.length ? rows : [element('p', 'No matching local names or aliases.', 'annotation')]),
        ...(doc.people.length > 1 ? [manual] : []));
}
async function previewMerge(doc: Tree, keep: string, retire: string): Promise<void> {
    const result = await request<{ tree: Tree; moved: number; retiredDuplicateRecords: number }>('native', { op: 'merge', tree: doc, keep, retire });
    if (doc !== tree()) return;
    show('Merge preview', element('p', `Keep ${name(keep)} and merge ${name(retire)} into that record.`),
        element('p', `${result.moved} references reassigned. ${result.retiredDuplicateRecords} duplicate claims retained as rejected.`, 'annotation'),
        form([], 'Confirm merge', signal => commit(result.tree, 'Merged person records', signal)));
}

async function moveHistory(index: number): Promise<void> {
    if (saving || index < 0 || index >= workspace.history.length) return;
    saving = true;
    try {
        const next = { ...workspace, cursor: index, version: crypto.randomUUID() };
        await save(key(), next, persisted);
        workspace = next;
        persisted = next.version;
        renderWorkspace();
        resetReview();
        alert('Revision restored.');
        await updateGraph();
    } finally {
        saving = false;
    }
}
function renderHistory(): void {
    required('undo', 'button').disabled = parentIndex(workspace) < 0;
    required('redo', 'button').disabled = nextIndex(workspace) < 0;
    const display = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
    const rows = workspace.history.map((revision, index) => {
        const parent = parentIndex(workspace, index);
        const label = index === workspace.cursor ? 'Current revision' : 'Revision ' + (index + 1);
        const relationship = parent < 0 ? '' : ' · from ' + (parent + 1);
        return record(revision.description, `${display.format(new Date(revision.at))} · ${label}${relationship}`,
            index === workspace.cursor ? undefined : button('Restore revision', () => safeguard(() => moveHistory(index))));
    });
    required('history', 'div').replaceChildren(...rows.reverse());
}

function openImport(): void {
    const input = element('input');
    input.type = 'file';
    input.accept = '.ged,.gedcom,.json';
    input.required = true;
    const label = element('label', 'Family file');
    label.append(input);
    const confirm = element('input');
    confirm.type = 'checkbox';
    const permission = element('label', 'I have permission to store and review these records locally.', 'check-label');
    confirm.required = true;
    permission.prepend(confirm);
    const proven = element('input');
    proven.type = 'checkbox';
    const policy = element('label', 'For GEDCOM, accept explicit proven single-parent mappings.', 'check-label');
    policy.prepend(proven);
    const replaceHistory = element('input');
    replaceHistory.type = 'checkbox';
    const replace = element('label', 'For a workspace backup, replace existing private revision history.', 'check-label');
    replace.prepend(replaceHistory);
    show('Import family', element('p', 'Import a tree JSON, workspace backup or GEDCOM 7 file into the private workspace.', 'annotation'),
        form([label, permission, policy, replace], 'Import into private workspace', async signal => {
            if (saving) throw new Error('Finish the current local write first.');
            const file = input.files?.[0];
            if (!file || file.size > MAX_HISTORY_BYTES) throw new Error('Choose a local backup up to 28 MiB.');
            const gedcomInput = /\.(ged|gedcom)$/i.test(file.name);
            if (gedcomInput && file.size > 2 * 1024 * 1024) throw new Error('GEDCOM imports have a 2 MiB limit.');
            saving = true;
            let description: string;
            try {
                const previous = await stored('private');
                const text = await file.text();
                let next: Workspace;
                if (gedcomInput) {
                    const result = await request<{ tree: Tree; disputed: number; unmappedLines: number }>('native',
                        { op: 'importGedcom', text, trustProvenSingleParent: proven.checked }, signal);
                    if (previous?.history[previous.cursor]?.tree.gedcomOriginal === result.tree.gedcomOriginal) {
                        throw new Error('The current private tree already contains this GEDCOM source.');
                    }
                    description = `Imported GEDCOM. ${result.disputed} parent claims need review. ${result.unmappedLines} source lines are preserved only in the original.`;
                    next = previous ? edit(previous, result.tree, description) : seed(result.tree, false);
                } else {
                    const parsed: unknown = JSON.parse(text);
                    const restored = decodedBackup(parsed);
                    if (restored) {
                        if (previous && !replaceHistory.checked) throw new Error('Confirm replacement of existing private revisions.');
                        for (const revision of restored.history) {
                            await request('native', { op: 'inspect', tree: revision.tree }, signal);
                        }
                        next = restored;
                        description = 'Restored private revision history.';
                    } else {
                        const doc = parsed as Tree;
                        await request('native', { op: 'inspect', tree: doc }, signal);
                        description = 'Restored a private family tree.';
                        next = previous ? edit(previous, doc, description) : seed(doc, false);
                    }
                }
                signal.throwIfAborted();
                await save('private', next, previous?.version ?? null);
            } finally {
                saving = false;
            }
            await activate(false);
            alert(description);
        }));
}

function openExport(): void {
    const doc = tree();
    const exportGedcom = (original: boolean) => safeguard(async () => {
        const result = await request<{ text: string; omitted: number }>('native', { op: 'exportGedcom', tree: doc, original });
        download(original ? 'kinweave-original.ged' : 'kinweave-mapped.ged', result.text, 'text/plain');
        alert(original ? 'Exported the preserved original.' : `Exported GEDCOM. ${result.omitted} unsupported entries or lines excluded.`);
    });
    const body = element('div', undefined, 'dialog-stack');
    body.append(button('Export current tree JSON', () => download('kinweave-private.json', JSON.stringify(doc))),
        button('Export workspace backup with revisions', () => download('kinweave-workspace.json', JSON.stringify(backup(workspace)))),
        button('Export supported GEDCOM fields', () => exportGedcom(false)),
        button('Export redacted relationship report', () => {
            if (!visiblePair) { alert('Choose a pair before exporting a report.', true); return; }
            const coded = new Map<string, number>();
            const code = (id: string) => {
                if (!coded.has(id)) coded.set(id, coded.size + 1);
                return coded.get(id)!;
            };
            code(visiblePair.left);
            code(visiblePair.right);
            const report = { schema: 1, projection: visiblePair.mode, truncated: visiblePair.truncated,
                paths: visiblePair.paths.map(path => ({ relation: path.relation, degree: path.degree, removed: path.removed,
                    ancestor: code(path.ancestor), left: path.left.map(code), right: path.right.map(code) })),
                assessment: review.report() };
            download('kinweave-redacted.json', JSON.stringify(report, null, 2));
        }));
    if (doc.gedcomOriginal) body.append(button('Export preserved GEDCOM original', () => exportGedcom(true)));
    show('Export family records', element('p', 'Tree exports may contain names and source notes. The redacted report replaces identities with local numeric labels. The path itself can still reveal family structure.', 'annotation'), body);
}

function privacy(): void {
    const controls = element('div', undefined, 'dialog-stack');
    const change = (demo: boolean) => { dismiss(); safeguard(async () => { await activate(demo); alert(''); }); };
    controls.append(button(workspace.demo ? 'Open private workspace' : 'Open synthetic example', () => change(!workspace.demo)),
        button('Audit record permissions', permissionAudit));
    if (workspace.demo) controls.append(element('p', 'Use this sandbox for synthetic records. Use the private workspace for personal records.', 'annotation'));
    if (!workspace.demo) controls.append(button('Erase private workspace', () => {
        show('Erase private workspace', element('p', 'This deletes the private tree and all its revisions from this browser. Files already exported stay on your device.', 'annotation'),
            form([], 'Erase private workspace', async signal => {
                if (saving) throw new Error('Finish the current local write first.');
                signal.throwIfAborted();
                await save('private', null, persisted);
                review.reset('');
                await activate(true);
                alert('Private workspace erased.');
            }));
    }, 'button danger'));
    show('Privacy controls',
        element('p', 'Kinweave saves each workspace in this browser. The loopback service computes requests in memory. It sends no telemetry and has no cloud workspace.', 'annotation'),
        element('p', 'Synthetic and private workspaces are stored separately. Review source consent before exporting.', 'annotation'), controls);
}

function permissionAudit(): void {
    const doc = tree();
    const counts = { unrecorded: 0, permissionRecorded: 0, synthetic: 0 };
    let visible = 0;
    for (const item of [...doc.people, ...doc.links ?? [], ...doc.unions ?? [], ...doc.facts ?? []]) {
        counts[item.provenance?.consent ?? 'unrecorded']++;
        if (item.provenance?.visibility === 'demo') visible++;
    }
    const stack = element('div', undefined, 'dialog-stack');
    stack.append(record('Consent unrecorded', String(counts.unrecorded)),
        record('Permission recorded', String(counts.permissionRecorded)), record('Synthetic', String(counts.synthetic)),
        record('Demo visibility', String(visible)), button('Back to privacy controls', privacy));
    show('Record permission audit', element('p', 'These counts reflect the current revision. Earlier revisions may contain different records.', 'annotation'), stack);
}

function connect(): void {
    document.querySelectorAll<HTMLButtonElement>('[data-panel]').forEach(control => control.addEventListener('click', () => navigate(control.dataset.panel as Tab)));
    projection.addEventListener('change', () => { mode = projection.value as Mode; resetReview(); void updateGraph(); });
    for (const picker of [left, right]) picker.addEventListener('change', () => { resetReview(); void updateGraph(true); });
    required('add-person', 'button').addEventListener('click', () => personEditor(tree(), commit));
    required('new-link', 'button').addEventListener('click', () => linkEditor(tree(), commit));
    required('new-union', 'button').addEventListener('click', () => unionEditor(tree(), commit));
    required('new-fact', 'button').addEventListener('click', () => factEditor(tree(), commit));
    required('open-import', 'button').addEventListener('click', openImport);
    required('open-export', 'button').addEventListener('click', openExport);
    required('open-privacy', 'button').addEventListener('click', privacy);
    required('undo', 'button').addEventListener('click', () => safeguard(() => moveHistory(parentIndex(workspace))));
    required('redo', 'button').addEventListener('click', () => safeguard(() => moveHistory(nextIndex(workspace))));
    required('zoom-out', 'button').addEventListener('click', () => { zoom = Math.max(.55, zoom / 1.15); renderDiagram(); });
    required('zoom-in', 'button').addEventListener('click', () => { zoom = Math.min(2.8, zoom * 1.15); renderDiagram(); });
    required('zoom-fit', 'button').addEventListener('click', () => { zoom = 1; renderDiagram(); wrap.scrollTo(0, 0); });
    new ResizeObserver(() => renderDiagram()).observe(wrap);
}

safeguard(async () => {
    await activate(sessionStorage.getItem('kinweave-view') !== 'private');
    connect();
});
