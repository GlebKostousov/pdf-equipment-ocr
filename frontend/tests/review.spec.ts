import { expect, test } from '@playwright/test';
import type { DocumentInfo, Draft, PageInfo, Snapshot } from '../src/lib/api';
import { startDraft, toItem } from '../src/lib/equipment';

test('Черновик переживает обновление, ошибка сохранения сохраняет ввод, подтверждение использует версию предпросмотра', async ({
  page,
  context,
}) => {
  const item = toItem({
    ...startDraft(1, 1),
    values: { name: 'Клапан', quantity: '2', unit: 'шт.' },
  });
  const doc: DocumentInfo = {
    id: 'training',
    source: 'Учебный лист.pdf',
    status: 'review',
    revision: 1,
    actions: ['review', 'verify_remaining'],
    total: 2,
    completed: 2,
    checked: 0,
    error: null,
    sha256: 'example',
  };
  const pages: PageInfo[] = [1, 2].map((n) => ({
    page: n,
    checked: false,
    status: 'completed',
    items: n === 1 ? [item] : [],
    rejected: 0,
    observed_items: n === 1 ? [item] : [],
  }));
  let draft: Draft | null = null,
    scanAvailable = false,
    allowSave = false,
    previewRevision = 1,
    bulkRequests = 0,
    tokenSequence = 0;
  const receivedTokens: (string | null)[] = [];
  let acceptConfirmation = false;
  page.on('dialog', (dialog) =>
    acceptConfirmation ? dialog.accept() : dialog.dismiss(),
  );
  await context.route('**/documents/training/page-*.jpg*', (route) =>
    scanAvailable
      ? route.fulfill({
          contentType: 'image/svg+xml',
          body: '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="400"><rect width="300" height="400" fill="white"/></svg>',
        })
      : route.fulfill({ status: 404 }),
  );
  await context.route('**/api/documents/training/**', async (route) => {
    const url = new URL(route.request().url()),
      path = url.pathname,
      method = route.request().method();
    if (path.endsWith('/draft') && method === 'PUT') {
      const change: Draft = route.request().postDataJSON();
      receivedTokens.push(change.draft_token ?? null);
      if (change.draft_token !== (draft?.draft_token ?? null))
        return route.fulfill({
          status: 409,
          json: { message: 'Другая вкладка изменила черновик.' },
        });
      draft = { ...change, draft_token: 'token-' + ++tokenSequence };
      return route.fulfill({ json: draft });
    }
    if (path.endsWith('/draft') && method === 'DELETE') {
      expect(url.searchParams.get('draft_token')).toBe(draft?.draft_token);
      draft = null;
      return route.fulfill({ status: 204 });
    }
    if (path.endsWith('/pages/1/review') && method === 'PUT') {
      expect(route.request().postDataJSON().draft_token).toBe(draft?.draft_token);
      if (!allowSave)
        return route.fulfill({
          status: 422,
          json: { message: 'Проверьте количество.' },
        });
      const request = route.request().postDataJSON();
      pages[0].items = request.items;
      draft = null;
      doc.revision++;
      return route.fulfill({ json: doc });
    }
    if (path.endsWith('/pages/1')) return route.fulfill({ json: pages[0] });
    if (path.endsWith('/verify-remaining/preview'))
      return route.fulfill({
        json: { revision: previewRevision, pages: [1, 2], unavailable_pages: [] },
      });
    if (path.endsWith('/verify-remaining')) {
      expect(route.request().postDataJSON().revision).toBe(previewRevision);
      bulkRequests++;
      doc.status = 'ready';
      doc.checked = 2;
      doc.actions = ['review', 'download'];
      return route.fulfill({ json: doc });
    }
    if (path.endsWith('/equipment.json'))
      return route.fulfill({ json: { source: doc.source } });
    if (path.endsWith('/review'))
      return route.fulfill({
        json: { document: doc, pages, attributes: {}, draft } satisfies Snapshot,
      });
    throw new Error('Неожиданный запрос ' + path);
  });
  await page.setViewportSize({ width: 1366, height: 840 });
  await page.goto('/documents/training/review');
  const confirmPage = page.getByRole('button', { name: 'Отметить лист проверенным' }),
    bulk = page.getByRole('button', { name: /Подтвердить оставшиеся/ });
  await expect(page.getByRole('alert')).toContainText('Скан не загрузился');
  await expect(confirmPage).toBeDisabled();
  scanAvailable = true;
  await page.getByRole('button', { name: 'Повторить загрузку скана' }).click();
  await expect(confirmPage).toBeEnabled();
  await page.getByLabel('Наименование', { exact: true }).fill('Регулятор');
  await expect(bulk).toBeDisabled();
  await expect(confirmPage).toBeDisabled();
  await expect(page.getByText('Черновик сохранён.', { exact: false })).toBeVisible();
  const second = await context.newPage();
  await second.goto('/documents/training/review');
  await expect(second.getByText('Восстановлен черновик позиции.')).toBeVisible();
  await page.getByLabel('Наименование', { exact: true }).fill('Регулятор расхода');
  await expect(page.getByText('Черновик сохранён.', { exact: false })).toBeVisible();
  await second.getByLabel('Наименование', { exact: true }).fill('Несохранённая копия');
  await expect(
    second.getByRole('link', { name: 'Открыть актуальную версию в новой вкладке' }),
  ).toBeVisible();
  await expect(second.getByLabel('Наименование', { exact: true })).toHaveValue(
    'Несохранённая копия',
  );
  expect(receivedTokens).toEqual([null, 'token-1', 'token-1']);
  await second.close();
  await page.reload();
  await expect(page.getByText('Восстановлен черновик позиции.')).toBeVisible();
  await expect(page.getByLabel('Наименование', { exact: true })).toHaveValue(
    'Регулятор расхода',
  );
  await page.getByRole('button', { name: 'Следующий лист' }).click();
  await expect(page.getByLabel('Лист документа')).toHaveValue('1');
  await page.getByRole('button', { name: 'Сохранить позицию' }).click();
  await expect(page.getByRole('alert')).toContainText('Проверьте количество');
  await expect(page.getByLabel('Наименование', { exact: true })).toHaveValue(
    'Регулятор расхода',
  );
  allowSave = true;
  await page.getByRole('button', { name: 'Сохранить позицию' }).click();
  await expect(
    page.getByRole('button', { name: 'Регулятор расхода', exact: true }),
  ).toBeVisible();
  await bulk.click();
  await expect(page.getByRole('alert')).toContainText('Документ изменился');
  await page.getByRole('button', { name: 'Добавить позицию' }).click();
  await page.getByLabel('Наименование', { exact: true }).fill('Новая строка');
  await expect(page.getByText('Черновик сохранён.', { exact: false })).toBeVisible();
  acceptConfirmation = true;
  await page.getByRole('button', { name: 'Отменить правки' }).click();
  await expect(bulk).toBeEnabled();
  expect(draft).toBeNull();
  acceptConfirmation = false;
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  previewRevision = doc.revision;
  await bulk.click();
  await expect(bulk).toBeEnabled();
  expect(bulkRequests).toBe(0);
  acceptConfirmation = true;
  await bulk.click();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Скачать JSON' }).click();
  expect((await download).suggestedFilename()).toBe('equipment.json');
  expect(bulkRequests).toBe(1);
});

test('Повтор обновляет выбранный лист, а массовое удаление отправляет одну правку', async ({
  page,
}) => {
  const makeItem = (name: string) =>
    toItem({
      ...startDraft(1, 0),
      values: { name, quantity: '2' },
    });
  const result = ['Клапан', 'Кран', 'Насос'].map(makeItem);
  const doc: DocumentInfo = {
    id: 'reread',
    source: 'Учебный лист.pdf',
    status: 'review',
    revision: 0,
    actions: ['review', 'verify_remaining'],
    total: 1,
    completed: 1,
    checked: 0,
    error: null,
    sha256: 'example',
  };
  const sheet: PageInfo = {
    page: 1,
    status: 'completed',
    checked: false,
    items: [],
    observed_items: [],
    rejected: 0,
  };
  let rereads = 0;
  let saves = 0;
  page.on('dialog', (dialog) => dialog.accept());
  await page.route('**/documents/reread/page-1.jpg*', (route) =>
    route.fulfill({ status: 404 }),
  );
  await page.route(/\/api\/documents\/reread(?:\/|$)/, async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/pages/1/reread')) {
      expect(route.request().postDataJSON()).toEqual({ revision: 0 });
      rereads++;
      doc.revision++;
      return route.fulfill({
        status: 202,
        json: { ...doc, status: 'queued', actions: [], completed: 0 },
      });
    }
    if (path.endsWith('/pages/1/review')) {
      const request = route.request().postDataJSON();
      expect(request.revision).toBe(1);
      expect(request.items.map((item: { name: string }) => item.name)).toEqual([
        'Насос',
      ]);
      sheet.items = request.items;
      saves++;
      return route.fulfill({ json: { ...doc, revision: 2 } });
    }
    if (path.endsWith('/pages/1')) return route.fulfill({ json: sheet });
    if (path.endsWith('/review'))
      return route.fulfill({
        json: { document: doc, pages: [sheet], attributes: {}, draft: null },
      });
    sheet.items = result;
    return route.fulfill({ json: doc });
  });
  await page.goto('/documents/reread/review');
  await page.getByRole('button', { name: 'Отправить на проверку' }).click();
  await expect(page.getByText('Лист 1 распознан. Позиции обновлены.')).toBeVisible();
  await page.getByRole('checkbox', { name: 'Выбрать: Клапан' }).check();
  await page.getByRole('checkbox', { name: 'Выбрать: Кран' }).check();
  await page.getByRole('button', { name: 'Удалить выбранные (2)' }).click();
  await expect(page.getByRole('checkbox')).toHaveCount(1);
  await expect(page.getByRole('checkbox', { name: 'Выбрать: Насос' })).toBeVisible();
  expect([rereads, saves]).toEqual([1, 1]);
});

test('На узком экране пустой кабинет доступен с клавиатуры, неудачная загрузка оставляет выбранный PDF', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.route('**/api/documents**', (route) =>
    route.request().method() === 'POST'
      ? route.fulfill({
          status: 503,
          json: { message: 'Распознавание временно недоступно.' },
        })
      : route.fulfill({ json: [] }),
  );
  await page.goto('/');
  await expect(page.getByText('Документов пока нет.', { exact: false })).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Перейти к содержимому' })).toBeFocused();
  await page.getByLabel('Исходный PDF').setInputFiles({
    name: 'пример.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4'),
  });
  await page.getByRole('button', { name: 'Распознать', exact: true }).click();
  await expect(page.getByRole('alert')).toHaveText(
    'Распознавание временно недоступно.',
  );
  await expect(page.getByLabel('Исходный PDF')).toHaveValue(/пример.pdf/);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
