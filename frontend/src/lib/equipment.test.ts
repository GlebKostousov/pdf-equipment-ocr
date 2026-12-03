import { describe, expect, it, vi } from 'vitest';
import { band, pageStatus, startDraft, toItem } from './equipment';
import { createCatalog } from './data';
import type { DocumentInfo, PageInfo } from './api';

describe('Привязка позиции к скану', () => {
  it('при ручной привязке у края листа заменяет прежнюю полосу и сохраняет исходную сноску', () => {
    const draft = startDraft(3, 8);
    draft.values = { name: 'Клапан', quantity: '2' };
    const item = {
      ...toItem(draft),
      origin: 'luna' as const,
      quantity_raw: '2*',
      source_start_y: 10,
      source_end_y: 15,
      source_y: 12,
      source_left_x: 10,
      source_right_x: 70,
    };
    const edited = startDraft(3, 8, item);
    edited.manual_x = 99;
    edited.marker = 0;
    const saved = toItem(edited, item);
    expect(saved).toMatchObject({
      id: item.id,
      page: 3,
      quantity_raw: '2*',
      origin: 'luna',
      edited: true,
      source_start_y: null,
      source_end_y: null,
    });
    expect(band(saved)).toEqual({ top: 0, height: 1.3, left: 96, width: 4 });
    edited.values.quantity = '4';
    expect(toItem(edited, item).quantity_raw).toBeNull();
  });
  it('не показывает приблизительную координату как подтверждённую полосу', () => {
    const item = toItem(startDraft(2, 1));
    expect(band({ ...item, source_y: 0 })).toBeNull();
    expect(
      band({ ...item, source_y: 0, source_left_x: 70, source_right_x: 70 }),
    ).toBeNull();
  });
  it('отличает отсутствие строк после распознавания от ожидания и сбоя', () => {
    const p: PageInfo = {
      page: 2,
      checked: false,
      status: 'completed',
      items: [],
      rejected: 0,
    };
    expect(pageStatus(p)).toBe('Нет позиций');
    expect(pageStatus({ ...p, status: 'pending' })).toBe('Ждёт распознавания');
    expect(pageStatus({ ...p, status: 'error' })).toBe('Нужен повтор');
  });
});
describe('Каталог документов', () => {
  it('объединяет параллельные загрузки и обновляет первую страницу после возврата из проверки', async () => {
    const doc: DocumentInfo = {
      id: 'a',
      source: '1.pdf',
      sha256: 'hash',
      status: 'review',
      revision: 1,
      total: 1,
      completed: 1,
      checked: 0,
      error: null,
      actions: ['review'],
    };
    const fetch = vi
      .fn()
      .mockResolvedValueOnce({ rows: [doc], next: null })
      .mockResolvedValueOnce({
        rows: [{ ...doc, status: 'ready', checked: 1 }],
        next: null,
      });
    const catalog = createCatalog(fetch);
    await Promise.all([catalog.read(), catalog.read()]);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(catalog.cached()?.rows[0].checked).toBe(0);
    await catalog.read();
    expect(catalog.cached()?.rows[0].checked).toBe(1);
  });
});
