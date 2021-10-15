import { element } from './dom.js';
import { field, form, show } from './forms.js';

export interface SharingSummary {
    total: number;
    longest: number;
    count: number;
    method: string;
    build: string;
    threshold: number;
    uncertainty: number | null;
}
function numeric(label: string, max: number, step: number, value?: number | null) {
    const input = element('input');
    input.type = 'number';
    input.min = '0';
    input.max = String(max);
    input.step = String(step);
    input.value = value == null ? '' : String(value);
    const row = element('label', label);
    row.append(input);
    return { row, input };
}
export function sharingDialog(current: SharingSummary | null, callback: (summary: SharingSummary) => void) {
    const total = numeric('Total shared cM', 15000, .01, current?.total);
    const longest = numeric('Longest reported segment in cM', 15000, .01, current?.longest);
    const count = numeric('Reported segment count', 1000, 1, current?.count);
    const method = field('Measurement method', current?.method, 80, true);
    const build = field('Genomic coordinate build', current?.build, 40, true);
    const threshold = numeric('Reporting threshold in cM', 1000, .01, current?.threshold);
    const uncertainty = numeric('Total cM uncertainty, optional', 15000, .01, current?.uncertainty);
    for (const item of [total, longest, count, threshold]) item.input.required = true;
    const permission = element('input');
    permission.type = 'checkbox';
    permission.required = true;
    const consent = element('label', 'I have permission from both people to review this aggregate summary.', 'check-label');
    consent.prepend(permission);
    const details = element('p', 'This summary stays in the current review tab and is excluded from the candidate weights. Measurement methods use different segment thresholds.', 'annotation');
    show('Optional sharing summary', details,
        form([total.row, longest.row, count.row, method.row, build.row, threshold.row, uncertainty.row, consent],
            'Review summary', async () => {
                const summary = { total: total.input.valueAsNumber, longest: longest.input.valueAsNumber,
                    count: count.input.valueAsNumber, threshold: threshold.input.valueAsNumber,
                    uncertainty: uncertainty.input.value === '' ? null : uncertainty.input.valueAsNumber,
                    method: method.input.value.trim(), build: build.input.value.trim() };
                if (!summary.method || !summary.build) throw new Error('Enter a measurement method and coordinate build.');
                if (summary.longest > summary.total || (summary.count === 0 && summary.total > 0) ||
                    (summary.count > 0 && (summary.longest === 0 || summary.longest < summary.threshold))) {
                    throw new Error('Segment count, longest segment, total and threshold must agree.');
                }
                callback(summary);
            }));
}
