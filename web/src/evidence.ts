import { request } from './api.js';
import { button, element, record, required } from './dom.js';
import { fieldChoice, form, show } from './forms.js';
import { sharingDialog } from './sharing.js';
import type { SharingSummary } from './sharing.js';
import type { Answer, AnswerValue, Assessment, Pair } from './types.js';

const QUESTION_NAMES: Record<string, string> = {
    parents: 'Shared parent', grandparent: 'Shared grandparent', greatGrandparent: 'Shared great-grandparent',
    sameGeneration: 'Same generation', olderAncestor: 'Older documented ancestor',
};
const questions = required('questionnaire', 'div');
const results = required('posterior', 'div');
const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 1 });

export class Review {
    private answers: Answer[] = [];
    private population = 'record_review';
    private result: Assessment | null = null;
    private appliedObservations: Answer[] = [];
    private token: AbortController | undefined;
    private pairTitle = '';
    private pedigreeFacts: string[] = [];
    private summary: SharingSummary | null = null;

    reset(pairTitle: string): void {
        this.token?.abort();
        this.answers = [];
        this.result = null;
        this.appliedObservations = [];
        this.pairTitle = pairTitle;
        this.summary = null;
        this.pedigreeFacts = [];
    }

    setPaths(pair: Pair): void {
        const evidence = new Set<string>();
        for (const path of pair.paths) {
            const a = path.left.length - 1, b = path.right.length - 1;
            if (a === 1 && b === 1) evidence.add('parents');
            if (a === 2 && b === 2) evidence.add('grandparent');
            if (a === 3 && b === 3) evidence.add('greatGrandparent');
            if (a >= 3 && b >= 3) evidence.add('olderAncestor');
        }
        this.pedigreeFacts = pair.mode === 'biological' ? [...evidence] : [];
    }

    async refresh(): Promise<void> {
        this.token?.abort();
        const controller = new AbortController();
        this.token = controller;
        if (!this.pairTitle) {
            questions.replaceChildren(element('p', 'Choose two people in the pedigree before reviewing evidence.', 'annotation'));
            results.replaceChildren();
            return;
        }
        questions.setAttribute('aria-busy', 'true');
        try {
            const submitted = this.answers.slice();
            const answer = await request<Assessment>('assessment', { answers: submitted, population: this.population }, controller.signal);
            if (!controller.signal.aborted) {
                this.result = answer;
                this.appliedObservations = submitted;
                this.render();
            }
        } catch (error) {
            if (!controller.signal.aborted) questions.replaceChildren(element('p', error instanceof Error ? error.message : 'Evidence review is unavailable.', 'form-error'));
        } finally {
            if (!controller.signal.aborted) questions.removeAttribute('aria-busy');
        }
    }

    report() {
        const result = this.result;
        if (!result) return null;
        return {
            population: result.population, disposition: result.disposition,
            reason: result.reason, confidenceSet: result.confidenceSet,
            candidates: result.candidates,
            observations: this.appliedObservations.map(({ key, value }) => ({ key, value })),
        };
    }

    private answer(key: string, value: AnswerValue, group?: string): void {
        this.answers = [...this.answers.filter(answer => answer.key !== key), { key, value, group }];
        void this.refresh();
    }

    private render(): void {
        const result = this.result!;
        const scope = fieldChoice('Sampling population', [['record_review', 'Pairs chosen for record review'], ['wide_screen', 'Wider screening population']], this.population);
        scope.input.addEventListener('change', () => {
            this.population = scope.input.value;
            void this.refresh();
        });
        const content: HTMLElement[] = [element('p', this.pairTitle, 'minor-heading'), scope.row];
        if (result.question) {
            const next = result.question;
            const card = element('div', undefined, 'question');
            card.append(element('h3', next.prompt), element('p', next.rationale, 'annotation'));
            const actions = element('div', undefined, 'row-actions');
            for (const [value, label] of [['yes', 'Yes'], ['no', 'No'], ['skip', 'Skip']] as const) {
                actions.append(button(label, () => this.answer(next.key, value), value === 'yes' ? 'button solid' : 'button'));
            }
            actions.append(button('Set source group', () => this.revise(next.key, 'skip')));
            card.append(actions);
            content.push(card);
        } else {
            content.push(element('p', 'All available questions have been reviewed.', 'annotation'));
        }
        const present = this.pedigreeFacts.filter(key => !this.answers.some(answer => answer.key === key));
        if (present.length) {
            const documented = element('details', undefined, 'path-detail');
            documented.append(element('summary', 'Facts from accepted paths'),
                element('p', present.map(key => QUESTION_NAMES[key]!).join(' · '), 'annotation'),
                button('Use these path facts', () => {
                    this.answers.push(...present.map(key => ({ key, value: 'yes' as const, group: 'accepted-tree' })));
                    void this.refresh();
                }));
            content.push(documented);
        }
        const sharing = element('div', undefined, 'question');
        sharing.append(button(this.summary ? 'Edit optional sharing summary' : 'Review optional sharing summary', () => {
            sharingDialog(this.summary, summary => { this.summary = summary; this.render(); });
        }));
        if (this.summary) {
            sharing.append(element('p', `${this.summary.total} cM across ${this.summary.count} reported segments. Current tab only.`, 'annotation'),
                button('Clear sharing summary', () => { this.summary = null; this.render(); }));
        }
        content.push(sharing);
        if (this.answers.length) {
            content.push(element('h3', 'Previous answers', 'minor-heading'));
            for (const row of this.answers) {
                content.push(record(QUESTION_NAMES[row.key] ?? row.key, row.value + (row.group ? ' · shared source' : ''),
                    button('Revise', () => this.revise(row.key, row.value, row.group))));
            }
            content.push(button('Clear answers', () => { this.answers = []; void this.refresh(); }));
        }
        questions.replaceChildren(...content);
        const hero = element('div', undefined, 'result-hero');
        hero.append(element('small', 'Assessment'), element('strong', result.disposition), element('p', result.reason));
        const rows = result.candidates.map(candidate => {
            const row = element('div', undefined, 'weight-row');
            const heading = element('div');
            heading.append(element('span', candidate.label), element('strong', percent.format(candidate.weight)));
            const bar = element('progress');
            bar.max = 1;
            bar.value = candidate.weight;
            bar.setAttribute('aria-label', candidate.label);
            row.append(heading, bar);
            if (candidate.against) row.append(element('small',
                `Against: ${QUESTION_NAMES[candidate.against.key] ?? candidate.against.key}, ${candidate.against.answer}.`, 'annotation'));
            return row;
        });
        results.replaceChildren(hero, element('p', `${result.confidenceSet.length} candidates cover ${percent.format(result.credibleMass)} of model weight.`, 'annotation'), ...rows);
    }

    private revise(key: string, value: AnswerValue, currentGroup?: string): void {
        const choice = fieldChoice<AnswerValue>('Answer', [['yes', 'Yes'], ['no', 'No'], ['skip', 'Skip']], value);
        const group = fieldChoice('Source grouping', [['', 'Separate source'], ['records-a', 'Shared record group A'],
            ['records-b', 'Shared record group B'], ['records-c', 'Shared record group C']], currentGroup);
        show(QUESTION_NAMES[key] ?? 'Revise answer', form([choice.row, group.row], 'Save answer', async () => {
            this.answer(key, choice.value(), group.value() || undefined);
        }));
    }
}
