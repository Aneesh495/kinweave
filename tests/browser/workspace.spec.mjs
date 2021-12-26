import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';

async function opened(page) {
    await page.goto('/');
    await expect(page.getByText('2 distinct relationship labels')).toBeVisible();
}

async function capture(page, testInfo, file) {
    const path = testInfo.outputPath(file);
    await page.screenshot({ path, fullPage: true, animations: 'disabled' });
    await testInfo.attach(file, { path, contentType: 'image/png' });
}

test('mixed pedigree, remove disputed claim, answer, abstain and reopen', async ({ page }, testInfo) => {
    const pageErrors = [];
    const failedApi = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    page.on('response', response => {
        if (response.url().includes('/api/') && response.status() >= 400) failedApi.push(response.status());
    });
    await opened(page);
    await expect(page.getByRole('button', { name: 'Edit Juniper Vale' })).toBeVisible();
    await expect(page.getByText('Pedigree kinship φ 7.03%')).toBeVisible();
    await page.getByText('2nd cousin · 1').click();
    await expect(page.locator('.path-row').getByText('Hollis Vale', { exact: true })).toBeVisible();
    await capture(page, testInfo, 'pedigree.png');
    await page.getByRole('button', { name: 'Review 1 disputed link' }).click();
    await expect(page.getByText('Kinship range across declared alternatives')).toBeVisible();
    await expect(page.getByText(/7\.0313% across 2 evaluated scenarios/)).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Disputed parentage' })).toBeVisible();
    await page.getByRole('button', { name: 'Edit disputed link' }).click();
    await expect(page.getByLabel('Record status')).toHaveValue('disputed');
    await page.getByRole('button', { name: 'Remove link', exact: true }).click();
    await page.getByRole('button', { name: 'Remove record', exact: true }).click();
    await expect(page.getByRole('dialog')).toBeHidden();
    await expect(page.locator('#workspace-summary')).toContainText('0 disputed');
    await expect(page.getByText('2 distinct relationship labels')).toBeVisible();
    await page.getByRole('button', { name: 'Review evidence', exact: true }).click();
    await expect(page.getByText('Insufficient evidence')).toBeVisible();
    const before = await page.locator('progress').evaluateAll(items => items.map(item => item.value));
    await page.getByRole('button', { name: 'Yes', exact: true }).click();
    await expect(page.getByText('Previous answers')).toBeVisible();
    const after = await page.locator('progress').evaluateAll(items => items.map(item => item.value));
    expect(before).toHaveLength(8);
    expect(after).toHaveLength(8);
    expect(after).not.toEqual(before);
    await expect(page.getByText('Insufficient evidence')).toBeVisible();
    await capture(page, testInfo, 'evidence.png');
    await page.reload();
    await expect(page.locator('#workspace-summary')).toContainText('0 disputed');
    await page.getByRole('button', { name: 'Revision history' }).click();
    await page.getByRole('button', { name: 'Undo', exact: true }).click();
    await expect(page.locator('#workspace-summary')).toContainText('1 disputed');
    await page.getByRole('button', { name: 'Redo', exact: true }).click();
    await expect(page.locator('#workspace-summary')).toContainText('0 disputed');
    expect(pageErrors).toEqual([]);
    expect(failedApi).toEqual([]);
});

test('keyboard edit, validation recovery and narrow viewport', async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await opened(page);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await capture(page, testInfo, 'narrow.png');
    const node = page.getByRole('button', { name: 'Edit Juniper Vale' });
    await node.focus();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('heading', { name: 'Edit person' })).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toBeHidden();
    await page.getByRole('button', { name: 'Add person', exact: true }).click();
    await page.getByLabel('Display name').fill('Fiction Example');
    await page.getByLabel('Birth date or range').fill('1900-02-29');
    await page.getByRole('button', { name: 'Save person' }).click();
    await expect(page.getByRole('alert')).toContainText('Invalid partial calendar date');
    await page.getByLabel('Birth date or range').fill('1904-02-29');
    await page.getByRole('button', { name: 'Save person' }).click();
    await expect(page.getByRole('dialog')).toBeHidden();
    await expect(page.locator('#workspace-summary')).toContainText('17 people');
    await page.reload();
    await expect(page.locator('#workspace-summary')).toContainText('17 people');
});

test('private GEDCOM import, report redaction, export and erasure', async ({ page }) => {
    await opened(page);
    await page.getByRole('button', { name: 'Import', exact: true }).click();
    const file = '0 HEAD\n1 GEDC\n2 VERS 7.0\n0 @I1@ INDI\n1 NAME Synthetic Private One\n'
        + '0 @I2@ INDI\n1 NAME Synthetic Private Two\n1 FAMC @F1@\n2 PEDI BIRTH\n2 STAT PROVEN\n'
        + '0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n0 TRLR\n';
    await page.getByLabel('Family file').setInputFiles({ name: 'test.ged', mimeType: 'text/plain', buffer: Buffer.from(file) });
    await page.getByLabel('I have permission').check();
    await page.getByLabel('For GEDCOM').check();
    await page.getByRole('button', { name: 'Import into private workspace' }).click();
    await expect(page.getByText('Private tree', { exact: true })).toBeVisible();
    await expect(page.locator('.result-hero strong')).toHaveText('parent');
    await page.getByRole('button', { name: 'Export', exact: true }).click();
    const reportPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export redacted relationship report' }).click();
    const report = await reportPromise;
    const data = await readFile(await report.path(), 'utf8');
    expect(data).not.toContain('Synthetic Private');
    expect(JSON.parse(data).paths[0].relation).toBe('parent');
    const originalPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export preserved GEDCOM original' }).click();
    expect(await readFile(await (await originalPromise).path(), 'utf8')).toBe(file);
    const privatePromise = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export current tree JSON' }).click();
    const backup = await readFile(await (await privatePromise).path());
    await page.keyboard.press('Escape');
    await page.getByRole('button', { name: 'Privacy controls' }).click();
    await page.getByRole('button', { name: 'Erase private workspace' }).click();
    await page.getByRole('button', { name: 'Erase private workspace', exact: true }).click();
    await expect(page.getByText('Private workspace erased.')).toBeVisible();
    await expect(page.getByText('2 distinct relationship labels')).toBeVisible();
    await page.getByRole('button', { name: 'Privacy controls' }).click();
    await page.getByRole('button', { name: 'Open private workspace' }).click();
    await expect(page.locator('#workspace-summary')).toContainText('0 people');
    await page.getByRole('button', { name: 'Import', exact: true }).click();
    await page.getByLabel('Family file').setInputFiles({ name: 'backup.json', mimeType: 'application/json', buffer: backup });
    await page.getByLabel('I have permission').check();
    await page.getByRole('button', { name: 'Import into private workspace' }).click();
    await expect(page.locator('.result-hero strong')).toHaveText('parent');
});

test('uses documented path facts and keeps a consented sharing summary ephemeral', async ({ page }) => {
    await opened(page);
    await page.getByRole('button', { name: 'Review evidence', exact: true }).click();
    await page.getByText('Facts from accepted paths').click();
    await page.getByRole('button', { name: 'Use these path facts' }).click();
    await expect(page.getByText('Previous answers')).toBeVisible();
    await expect(page.getByText('Insufficient evidence')).toBeVisible();
    const before = await page.locator('progress').evaluateAll(items => items.map(item => item.value));
    await page.getByRole('button', { name: 'Review optional sharing summary' }).click();
    await page.getByLabel('Total shared cM', { exact: true }).fill('201');
    await page.getByLabel('Longest reported segment in cM').fill('36');
    await page.getByLabel('Reported segment count').fill('9');
    await page.getByLabel('Measurement method').fill('Synthetic example');
    await page.getByLabel('Genomic coordinate build').fill('Teaching coordinates');
    await page.getByLabel('Reporting threshold in cM').fill('7');
    await page.getByLabel('I have permission from both people').check();
    await page.getByRole('button', { name: 'Review summary', exact: true }).click();
    await expect(page.getByText('201 cM across 9 reported segments. Current tab only.')).toBeVisible();
    expect(await page.locator('progress').evaluateAll(items => items.map(item => item.value))).toEqual(before);
    await page.reload();
    await page.getByRole('button', { name: 'Review evidence', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Review optional sharing summary' })).toBeVisible();
});

test('migrates older IndexedDB documents and retains branch history', async ({ page }) => {
    await opened(page);
    await page.evaluate(async () => {
        const db = await new Promise(resolve => {
            const req = indexedDB.open('kinweave-local', 2);
            req.onsuccess = () => resolve(req.result);
        });
        await new Promise((resolve, reject) => {
            const tx = db.transaction('workspace', 'readwrite');
            tx.objectStore('workspace').put({
                schema: 1, title: 'Older synthetic example',
                people: [{ id: 'a', name: 'A Fiction', aliases: ['Alias Fiction'] }, { id: 'b', name: 'B Fiction' }],
                links: [{ id: 'edge-1', child: 'b', parent: 'a', kind: 'biological' }],
            }, 'private');
            tx.oncomplete = resolve;
            tx.onerror = reject;
        });
        db.close();
        sessionStorage.setItem('kinweave-view', 'private');
    });
    await page.reload();
    await expect(page.locator('.result-hero strong')).toHaveText('parent');
    for (const name of ['C Fiction', 'D Fiction']) {
        await page.getByRole('button', { name: 'Add person', exact: true }).click();
        await page.getByLabel('Display name').fill(name);
        await page.getByRole('button', { name: 'Save person' }).click();
        await expect(page.getByRole('dialog')).toBeHidden();
    }
    await page.getByRole('button', { name: 'Revision history' }).click();
    await page.getByRole('button', { name: 'Undo', exact: true }).click();
    await expect(page.locator('#workspace-summary')).toContainText('3 people');
    await page.getByRole('button', { name: 'Add person', exact: true }).click();
    await page.getByLabel('Display name').fill('E Fiction');
    await page.getByRole('button', { name: 'Save person' }).click();
    await expect(page.getByRole('dialog')).toBeHidden();
    await expect(page.getByText(/Revision 3 · from 2/, { exact: false })).toBeVisible();
    await page.reload();
    await expect(page.locator('.result-hero strong')).toHaveText('parent');
    await page.getByRole('button', { name: 'People & records' }).click();
    await page.getByRole('searchbox', { name: 'Filter local records' }).fill('Alias Fiction');
    await expect(page.locator('#records strong').getByText('A Fiction', { exact: true })).toBeVisible();
});

test('prevents stale edits from a second browser tab', async ({ context, page }) => {
    await opened(page);
    const second = await context.newPage();
    await opened(second);
    await page.getByRole('button', { name: 'Add person', exact: true }).click();
    await page.getByLabel('Display name').fill('Saved Fiction');
    await page.getByRole('button', { name: 'Save person' }).click();
    await expect(page.getByRole('dialog')).toBeHidden();
    await second.getByRole('button', { name: 'Add person', exact: true }).click();
    await second.getByLabel('Display name').fill('Stale Fiction');
    await second.getByRole('button', { name: 'Save person' }).click();
    await expect(second.getByRole('alert')).toContainText('This tree changed in another tab');
    await second.reload();
    await expect(second.getByRole('button', { name: 'Edit Saved Fiction' })).toBeVisible();
    await expect(second.getByRole('button', { name: 'Edit Stale Fiction' })).toHaveCount(0);
});

test('restores an exported revision backup into a separate browser workspace', async ({ page }) => {
    await opened(page);
    await page.getByRole('button', { name: 'Add person', exact: true }).click();
    await page.getByLabel('Display name').fill('Backup Fiction');
    await page.getByRole('button', { name: 'Save person' }).click();
    await expect(page.getByRole('dialog')).toBeHidden();
    await page.getByRole('button', { name: 'Export', exact: true }).click();
    const pending = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export workspace backup with revisions' }).click();
    const data = await readFile(await (await pending).path());
    await page.keyboard.press('Escape');
    await page.getByRole('button', { name: 'Import', exact: true }).click();
    await page.getByLabel('Family file').setInputFiles({ name: 'workspace.json', mimeType: 'application/json', buffer: data });
    await page.getByLabel('I have permission to store').check();
    await page.getByRole('button', { name: 'Import into private workspace' }).click();
    await expect(page.getByText('Restored private revision history.')).toBeVisible();
    await expect(page.getByText('Private tree', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Revision history' }).click();
    await page.getByRole('button', { name: 'Undo', exact: true }).click();
    await expect(page.locator('#workspace-summary')).toContainText('16 people');
    await page.getByRole('button', { name: 'Redo', exact: true }).click();
    await expect(page.locator('#workspace-summary')).toContainText('17 people');
});

test('resolves an exclusive parentage group in one undoable revision', async ({ page }) => {
    await opened(page);
    await page.getByRole('button', { name: 'Review 1 disputed link' }).click();
    await page.getByRole('button', { name: 'Resolve alternative' }).click();
    await expect(page.getByText(/Accept Vera Reed as Opal/)).toBeVisible();
    await page.getByRole('button', { name: 'Confirm accepted parent claim' }).click();
    await expect(page.getByText(/Resolved parent alternative/)).toBeVisible();
    await expect(page.locator('#workspace-summary')).toContainText('0 disputed');
    await page.getByRole('button', { name: 'Revision history' }).click();
    await page.getByRole('button', { name: 'Undo', exact: true }).click();
    await expect(page.locator('#workspace-summary')).toContainText('1 disputed');
});

test('keeps redacted posterior exports paired with the applied observations', async ({ page }) => {
    await opened(page);
    let release;
    const delayed = new Promise(resolve => { release = resolve; });
    await page.route('**/api/assessment', async route => {
        if (route.request().postDataJSON().answers.length) await delayed;
        await route.continue();
    });
    await page.getByRole('button', { name: 'Review evidence', exact: true }).click();
    await expect(page.getByText('Insufficient evidence')).toBeVisible();
    try {
        const pendingRequest = page.waitForRequest(req =>
            req.url().includes('/api/assessment') && req.postDataJSON().answers.length === 1);
        await page.getByRole('button', { name: 'Yes', exact: true }).click();
        await pendingRequest;
        await page.getByRole('button', { name: 'Export', exact: true }).click();
        const download = page.waitForEvent('download');
        await page.getByRole('button', { name: 'Export redacted relationship report' }).click();
        const report = JSON.parse(await readFile(await (await download).path(), 'utf8'));
        expect(report.assessment.observations).toHaveLength(0);
    } finally {
        release();
    }
    await page.keyboard.press('Escape');
    await expect(page.getByText('Previous answers')).toBeVisible();
});
