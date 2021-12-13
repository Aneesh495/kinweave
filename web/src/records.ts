import { button, element, record } from './dom.js';
import { field, fieldChoice, form, personChoice, show, sourceFields, statusChoice } from './forms.js';
import type { Fact, Kind, Link, Person, Provenance, Tree, Union } from './types.js';

type Update = (tree: Tree, description: string, signal: AbortSignal) => Promise<void>;
const kinds: Array<[Kind, string]> = [
    ['biological', 'Biological'], ['adoptive', 'Adoptive'], ['legal', 'Legal'],
    ['foster', 'Foster'], ['step', 'Step'], ['unspecified', 'Unspecified'],
];
const identifier = () => crypto.randomUUID();

function replace<T extends { id: string }>(existing: T[], item: T): T[] {
    if (existing.some(row => row.id === item.id)) return existing.map(row => row.id === item.id ? item : row);
    return [...existing, item];
}
function remove(
    title: string, description: string, tree: Tree, change: (copy: Tree) => void, save: Update,
): void {
    show(title, element('p', description, 'annotation'), form([], 'Remove record', async signal => {
        const copy = structuredClone(tree);
        change(copy);
        await save(copy, title, signal);
    }));
}

export function personEditor(tree: Tree, save: Update, person?: Person): void {
    const name = field('Display name', person?.name, 160, true);
    const birth = field('Birth date or range', person?.birth, 21);
    const death = field('Death date or range', person?.death, 21);
    const place = field('Birth place', person?.place, 200);
    const aliases = field('Aliases separated by |', person?.aliases?.join(' | '), 1000);
    const provenance = sourceFields(person?.provenance);
    const identifierPerson = person?.id ?? identifier();
    const details = element('p', 'Dates can be a year, year and month, full day or slash-separated range.', 'annotation');
    const timeline = element('div', undefined, 'timeline');
    const facts = (tree.facts ?? []).filter(fact => fact.person === person?.id);
    if (person && facts.length) {
        timeline.append(element('h3', 'Source timeline', 'minor-heading'));
        for (const fact of facts.sort((a, b) => (a.date || '\uffff').localeCompare(b.date || '\uffff'))) {
            timeline.append(record(fact.label, [fact.date, fact.value, fact.provenance?.source].filter(Boolean).join(' · '),
                button('Edit fact', () => factEditor(tree, save, fact))));
        }
    }
    const removePerson = person ? button('Remove person', () => remove('Remove person',
        'This removes the person and their links, unions and facts from the current revision. Earlier revisions still contain them.',
        tree, draft => {
            draft.people = draft.people.filter(p => p.id !== person.id);
            draft.links = (draft.links ?? []).filter(link => link.child !== person.id && link.parent !== person.id);
            draft.facts = (draft.facts ?? []).filter(fact => fact.person !== person.id);
            draft.unions = (draft.unions ?? []).filter(union => union.left !== person.id && union.right !== person.id);
        }, save), 'button danger') : undefined;
    show(person ? 'Edit person' : 'Add person', details, form([name.row, aliases.row, birth.row, death.row, place.row, ...provenance.elements],
        'Save person', async signal => {
            const updated: Person = { id: identifierPerson, name: name.input.value.trim(), birth: birth.input.value.trim(),
                death: death.input.value.trim(), place: place.input.value.trim(), aliases: aliases.input.value.split('|').map(s => s.trim()).filter(Boolean),
                provenance: provenance.value() };
            await save({ ...tree, people: replace(tree.people, updated) }, person ? 'Edited person' : 'Added person', signal);
        }, removePerson), timeline);
}
export function linkEditor(tree: Tree, save: Update, link?: Link): void {
    if (tree.people.length < 2) { show('Add parent link', element('p', 'Add at least two people first.', 'annotation')); return; }
    const child = personChoice('Child', tree.people, link?.child);
    const parent = personChoice('Parent', tree.people, link?.parent ?? tree.people[1]?.id);
    const kind = fieldChoice('Parentage type', kinds, link?.kind);
    const status = statusChoice(link?.status);
    const group = field('Alternative parent group', link?.alternative, 100);
    const provenance = sourceFields(link?.provenance);
    const removeLink = link ? button('Remove link', () => remove('Remove parent link',
        'The current pedigree will no longer use this claim. The previous revision remains available.',
        tree, draft => { draft.links = (draft.links ?? []).filter(item => item.id !== link.id); }, save), 'button danger') : undefined;
    show(link ? 'Edit parent link' : 'Add parent link', ...(link?.alternative && link.status === 'disputed'
        ? [element('p', 'Use Resolve alternative in disputed parentage to accept this claim and reject competing options together.', 'annotation')]
        : []), form([child.row, parent.row, kind.row, status.row, group.row, ...provenance.elements],
        'Save parent link', async signal => {
            const updated: Link = { id: link?.id ?? identifier(), child: child.input.value, parent: parent.input.value,
                kind: kind.value(), status: status.value(), alternative: group.input.value.trim(), provenance: provenance.value() };
            await save({ ...tree, links: replace(tree.links ?? [], updated) }, link ? 'Edited parent link' : 'Added parent link', signal);
        }, removeLink));
}
export function unionEditor(tree: Tree, save: Update, union?: Union): void {
    if (tree.people.length < 2) { show('Add union', element('p', 'Add at least two people first.', 'annotation')); return; }
    const left = personChoice('First person', tree.people, union?.left);
    const right = personChoice('Second person', tree.people, union?.right ?? tree.people[1]?.id);
    const date = field('Union date or range', union?.date, 21);
    const status = statusChoice(union?.status);
    const provenance = sourceFields(union?.provenance);
    const removeUnion = union ? button('Remove union', () => remove('Remove union',
        'The current pedigree will no longer include this union.',
        tree, draft => { draft.unions = (draft.unions ?? []).filter(item => item.id !== union.id); }, save), 'button danger') : undefined;
    show(union ? 'Edit union' : 'Add union', form([left.row, right.row, date.row, status.row, ...provenance.elements],
        'Save union', async signal => {
            const updated: Union = { id: union?.id ?? identifier(), left: left.input.value, right: right.input.value,
                date: date.input.value.trim(), status: status.value(), provenance: provenance.value() };
            await save({ ...tree, unions: replace(tree.unions ?? [], updated) }, union ? 'Edited union' : 'Added union', signal);
        }, removeUnion));
}

export function factEditor(tree: Tree, save: Update, fact?: Fact): void {
    if (!tree.people.length) { show('Add source fact', element('p', 'Add a person first.', 'annotation')); return; }
    const person = personChoice('Person', tree.people, fact?.person);
    const label = field('Fact label', fact?.label, 100, true);
    const value = field('Observed value', fact?.value, 4000, true);
    const date = field('Observation date or range', fact?.date, 21);
    const status = statusChoice(fact?.status);
    const provenance = sourceFields(fact?.provenance);
    const removeFact = fact ? button('Remove source fact', () => remove('Remove source fact',
        'The current timeline will no longer include this observation.',
        tree, draft => { draft.facts = (draft.facts ?? []).filter(item => item.id !== fact.id); }, save), 'button danger') : undefined;
    show(fact ? 'Edit source fact' : 'Add source fact', form([person.row, label.row, value.row, date.row, status.row, ...provenance.elements],
        'Save source fact', async signal => {
            const updated: Fact = { id: fact?.id ?? identifier(), person: person.input.value, label: label.input.value.trim(), value: value.input.value.trim(),
                date: date.input.value.trim(), status: status.value(), provenance: provenance.value() };
            await save({ ...tree, facts: replace(tree.facts ?? [], updated) }, fact ? 'Edited source fact' : 'Added source fact', signal);
        }, removeFact));
}

export function describe(provenance?: Provenance): string {
    const consent = { unrecorded: 'Consent unrecorded', permissionRecorded: 'Permission recorded', synthetic: 'Synthetic' }[provenance?.consent ?? 'unrecorded'];
    return [provenance?.source, consent, provenance?.visibility === 'demo' ? 'Demo' : 'Private'].filter(Boolean).join(' · ');
}
