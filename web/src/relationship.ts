import { button, element } from './dom.js';
import type { Coefficient, Pair, Path } from './types.js';

const percentage = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 2 });

function pathDetail(path: Path, name: (id: string) => string) {
    const row = element('div', undefined, 'path-row');
    row.append(element('strong', name(path.ancestor)),
        element('p', path.left.map(name).join(' › '), 'annotation'),
        element('p', path.right.map(name).join(' › '), 'annotation'));
    return row;
}
export function pairView(
    target: HTMLElement, pair: Pair, kinship: Coefficient | null, name: (id: string) => string,
    evidence: () => void, alternatives: () => void,
): void {
    const grouped = new Map<string, Path[]>();
    for (const path of pair.paths) {
        const previous = grouped.get(path.relation) ?? [];
        previous.push(path);
        grouped.set(path.relation, previous);
    }
    const hero = element('div', undefined, 'result-hero');
    hero.append(element('small', grouped.size > 1 ? 'Closest displayed path' : 'From accepted records'),
        element('strong', pair.primary ?? 'Relationship unknown'),
        element('p', grouped.size > 1 ? `${grouped.size} distinct relationship labels`
            : pair.primary ? `${pair.paths.length} documented ${pair.paths.length === 1 ? 'path' : 'paths'}` : 'No connection found within the displayed projection.'));
    const content: HTMLElement[] = [hero];
    if (pair.truncated) content.push(element('p', 'Path search reached its display limit. Additional connections may exist.', 'annotation'));
    if (pair.paths.length) content.push(element('p', 'Shared ancestor paths', 'path-heading'));
    for (const [label, paths] of grouped) {
        const detail = element('details', undefined, 'path-detail');
        detail.open = paths[0]?.relation === pair.primary;
        detail.append(element('summary', label + ` · ${paths.length}`), ...paths.map(path => pathDetail(path, name)));
        content.push(detail);
    }
    if (pair.parallelFirstCousinBranches > 1 && pair.mode === 'biological') {
        content.push(element('p', pair.parallelFirstCousinBranches === 2
            ? 'Double first cousins through two documented branches.'
            : `${pair.parallelFirstCousinBranches} documented full first-cousin branches.`, 'annotation'));
    }
    if (pair.affinity && pair.affinity !== pair.primary) {
        content.push(element('p', 'Recorded affinity also applies: ' + pair.affinity + '.', 'annotation'));
    }
    if (pair.couples.length) {
        content.push(element('p', 'Shared parent pair: ' + pair.couples.map(couple => couple.map(name).join(' & ')).join('; '), 'annotation'));
    }
    if (kinship) {
        const math = element('details', undefined, 'path-detail');
        math.append(element('summary', `Pedigree kinship φ ${percentage.format(kinship.phi)}`),
            element('p', `Under distinct unrelated founders and missing parent slots. ${kinship.modeledPeople} people modeled.`, 'annotation'));
        content.push(math);
    }
    if (pair.disputedAncestralLinks) content.push(button(`Review ${pair.disputedAncestralLinks} disputed ${pair.disputedAncestralLinks === 1 ? 'link' : 'links'}`, alternatives, 'button action-wide'));
    content.push(button('Review evidence', evidence, 'button solid action-wide'));
    target.replaceChildren(...content);
}
