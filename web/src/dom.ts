export function required<K extends keyof HTMLElementTagNameMap>(id: string, tag: K): HTMLElementTagNameMap[K] {
    const element = document.getElementById(id);
    if (!element || element.localName !== tag) throw new Error('Missing interface element');
    return element as HTMLElementTagNameMap[K];
}
export function element<K extends keyof HTMLElementTagNameMap>(tag: K, text?: string, className?: string): HTMLElementTagNameMap[K] {
    const result = document.createElement(tag);
    if (text !== undefined) result.textContent = text;
    if (className) result.className = className;
    return result;
}
export function button(text: string, action: () => void, style = 'button'): HTMLButtonElement {
    const control = element('button', text, style);
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
}
export function option(select: HTMLSelectElement, value: string, label: string): void {
    const choice = element('option', label);
    choice.value = value;
    select.append(choice);
}
export function download(filename: string, value: string, type = 'application/json'): void {
    const href = URL.createObjectURL(new Blob([value], { type }));
    const link = element('a');
    link.href = href;
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
}
export function record(primary: string, secondary: string, action?: HTMLElement): HTMLElement {
    const row = element('div', undefined, 'record');
    const label = element('div');
    label.append(element('strong', primary), element('small', secondary));
    row.append(label);
    if (action) row.append(action);
    return row;
}
