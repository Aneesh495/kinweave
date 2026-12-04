import { element } from './dom.js';
import type { Link, Mode, Pair, Person, Tree } from './types.js';

const SVG = 'http://www.w3.org/2000/svg';
const NODE_W = 134;
const NODE_H = 44;
const GAP = 23;
const ROW_H = 92;
const MAX_NODES = 220;

function svg<K extends keyof SVGElementTagNameMap>(tag: K, attributes: Record<string, string | number>) {
    const node = document.createElementNS(SVG, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
    return node;
}
function text(contents: string, attrs: Record<string, string | number>) {
    const node = svg('text', attrs);
    node.textContent = contents;
    return node;
}
function key(child: string, parent: string): string { return child + '\0' + parent; }
function active(link: Link, mode: Mode): boolean {
    return link.kind === 'biological' || (mode === 'social' && link.kind !== 'unspecified');
}
function initial(name: string): string {
    return name.trim().split(/\s+/u).slice(0, 2).map(part => Array.from(part)[0] ?? '').join('').toLocaleUpperCase();
}
function displayName(name: string): string {
    const characters = Array.from(name);
    return characters.length > 16 ? characters.slice(0, 14).join('') + '…' : name;
}

export function draw(
    container: HTMLElement, tree: Tree, generations: Record<string, number>,
    pair: Pair | null, mode: Mode, zoom: number, availableWidth: number, edit: (id: string) => void,
): void {
    const paths = new Set<string>();
    const pathPeople = new Set<string>();
    for (const path of pair?.paths ?? []) {
        for (const branch of [path.left, path.right]) {
            branch.forEach(id => pathPeople.add(id));
            branch.slice(1).forEach((parent, i) => paths.add(key(branch[i]!, parent)));
        }
    }
    const first = new Set([pair?.left, pair?.right, ...pathPeople]);
    let people = tree.people;
    const visible = people.length > MAX_NODES;
    if (visible) people = [...people.filter(p => first.has(p.id)), ...people.filter(p => !first.has(p.id))].slice(0, MAX_NODES);
    if (!people.length) {
        container.replaceChildren(element('p', 'Add a person or import a family to draw the pedigree.', 'empty-graph'));
        return;
    }
    const members = new Map<string, Person[]>([]);
    for (const p of people) {
        const generation = String(generations[p.id] ?? 0);
        const row = members.get(generation) ?? [];
        row.push(p);
        members.set(generation, row);
    }
    const heights = [...members.keys()].sort((a, b) => Number(a) - Number(b));
    const width = Math.max(445, Math.max(...[...members.values()].map(row => row.length)) * (NODE_W + GAP) + 35);
    const height = heights.length * ROW_H + 30;
    const scale = Math.min(1, Math.max(.59, (availableWidth - 8) / width)) * zoom;
    const canvas = svg('svg', { width: Math.ceil(width * scale), height: Math.ceil(height * scale), viewBox: `0 0 ${width} ${height}`,
        role: 'group', 'aria-label': visible ? 'Pedigree diagram limited to 220 people' : 'Pedigree diagram' });
    const edges = svg('g', { 'aria-hidden': 'true' });
    canvas.append(edges);
    const coordinates = new Map<string, { x: number; y: number }>();
    const acceptedParents = new Map<string, string[]>();
    for (const link of tree.links ?? []) {
        if (active(link, mode) && (link.status ?? 'accepted') === 'accepted') {
            const list = acceptedParents.get(link.child) ?? [];
            list.push(link.parent);
            acceptedParents.set(link.child, list);
        }
    }
    const ranks = (id: string, fallback: number) => {
        const known = (acceptedParents.get(id) ?? []).flatMap(parent => coordinates.get(parent)?.x ?? []);
        return known.length ? known.reduce((sum, n) => sum + n, 0) / known.length : fallback;
    };
    for (const [rowIndex, generation] of heights.entries()) {
        const row = members.get(generation)!;
        row.sort((a, b) => ranks(a.id, pathPeople.has(a.id) ? width / 2 : width) -
            ranks(b.id, pathPeople.has(b.id) ? width / 2 : width) || a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
        const y = 35 + rowIndex * ROW_H;
        canvas.append(text('GEN ' + (Number(generation) + 1), { x: 14, y: y - 11, class: 'generation-label' }));
        for (const [index, p] of row.entries()) {
            const x = width / 2 + (index - (row.length - 1) / 2) * (NODE_W + GAP);
            coordinates.set(p.id, { x, y });
            const focus = p.id === pair?.left || p.id === pair?.right;
            const group = svg('g', { transform: `translate(${x - NODE_W / 2},${y})`, tabindex: 0,
                class: 'graph-node' + (pathPeople.has(p.id) ? ' path' : '') + (focus ? ' focus' : ''),
                role: 'button', 'aria-label': 'Edit ' + p.name });
            group.append(svg('rect', { class: 'node-back', x: 0, y: 0, width: NODE_W, height: NODE_H, rx: 7 }),
                svg('circle', { class: 'node-avatar', cx: 19, cy: 22, r: 12.5 }),
                text(initial(p.name), { x: 19, y: 25, 'text-anchor': 'middle', class: 'node-avatar-text' }),
                text(displayName(p.name), { x: 37, y: 19, class: 'node-name' }),
                text(p.birth || 'Date unknown', { x: 37, y: 33, class: 'node-meta' }));
            group.addEventListener('click', () => edit(p.id));
            group.addEventListener('keydown', event => {
                if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    edit(p.id);
                }
            });
            canvas.append(group);
        }
    }
    const lines: SVGPathElement[] = [];
    for (const link of tree.links ?? []) {
        if (link.status === 'rejected' || (!active(link, mode) && !(link.kind === 'unspecified' && link.status === 'disputed'))) continue;
        const parent = coordinates.get(link.parent), child = coordinates.get(link.child);
        if (!parent || !child) continue;
        const begin = parent.y + NODE_H, mid = (begin + child.y) / 2;
        const path = paths.has(key(link.child, link.parent)) && link.status !== 'disputed';
        const d = `M${parent.x},${begin} C${parent.x},${mid} ${child.x},${mid} ${child.x},${child.y}`;
        const line = svg('path', { d, class: 'edge' + (path ? ' path' : '') + (link.status === 'disputed' ? ' disputed' : '') });
        if (path) lines.push(line); else edges.append(line);
    }
    edges.append(...lines);
    container.replaceChildren(canvas);
}
