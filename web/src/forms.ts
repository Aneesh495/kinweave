import { button, element, option, required } from './dom.js';
import type { Consent, Person, Provenance, Status } from './types.js';

const dialog = required('dialog', 'dialog');
const body = required('dialog-body', 'div');
const title = required('dialog-title', 'h2');
const close = required('dialog-close', 'button');
close.addEventListener('click', () => dialog.close());

export function show(heading: string, ...content: HTMLElement[]): void {
    title.textContent = heading;
    body.replaceChildren(...content);
    if (!dialog.open) dialog.showModal();
}
export function dismiss(): void {
    if (dialog.open) dialog.close();
}
export function field(label: string, value = '', limit = 160, required = false) {
    const input = element('input');
    input.maxLength = limit;
    input.value = value;
    input.required = required;
    const row = element('label', label);
    row.append(input);
    return { row, input };
}
export function fieldChoice<T extends string>(label: string, values: Array<[T, string]>, defaultValue?: T) {
    const row = element('label', label);
    const input = element('select');
    values.forEach(([value, label]) => option(input, value, label));
    if (defaultValue !== undefined) input.value = defaultValue;
    row.append(input);
    return { row, input, value: () => input.value as T };
}
export function personChoice(label: string, people: Person[], choice?: string) {
    return fieldChoice(label, people.map(p => [p.id, p.name]), choice);
}
export function statusChoice(current?: Status) {
    return fieldChoice<Status>('Record status', [['accepted', 'Accepted'], ['disputed', 'Disputed'], ['rejected', 'Rejected']], current ?? 'accepted');
}
export function sourceFields(provenance?: Provenance) {
    const source = field('Source reference', provenance?.source, 200);
    const note = field('Source note', provenance?.note, 4000);
    const consent = fieldChoice<Consent>('Consent', [['unrecorded', 'Unrecorded'], ['permissionRecorded', 'Permission recorded'], ['synthetic', 'Synthetic']], provenance?.consent);
    return {
        elements: [source.row, note.row, consent.row],
        value: (): Provenance => ({ source: source.input.value.trim(), note: note.input.value.trim(),
            consent: consent.value(), visibility: consent.value() === 'synthetic' && provenance?.visibility === 'demo' ? 'demo' : 'private' }),
    };
}

export function form(
    fields: HTMLElement[], label: string, action: (signal: AbortSignal) => Promise<void>, additional?: HTMLButtonElement,
): HTMLFormElement {
    const form = element('form');
    const view = () => form.isConnected && body.contains(form);
    const feedback = element('p', undefined, 'form-error');
    feedback.setAttribute('role', 'alert');
    feedback.hidden = true;
    const controls = element('div', undefined, 'row-actions');
    const submit = element('button', label, 'button solid');
    submit.type = 'submit';
    controls.append(submit, button('Cancel', dismiss));
    if (additional) controls.append(additional);
    form.append(...fields, feedback, controls);
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (!form.reportValidity() || submit.disabled) return;
        submit.disabled = true;
        feedback.hidden = true;
        const cancellation = new AbortController();
        const abort = () => cancellation.abort();
        dialog.addEventListener('close', abort, { once: true });
        try {
            await action(cancellation.signal);
            if (form.isConnected) dismiss();
        } catch (error) {
            if (!cancellation.signal.aborted) {
                feedback.textContent = error instanceof Error ? error.message : 'Operation failed.';
                feedback.hidden = false;
            }
        } finally {
            dialog.removeEventListener('close', abort);
            submit.disabled = false;
        }
    });
    return form;
}
