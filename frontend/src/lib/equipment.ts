/** Преобразуй данные оборудования между формой, API и подсветкой скана. */
import type { Draft, Item, PageInfo } from './api';

export const missing = '—';
const attributes = [
  'equipment_type',
  'manufacturer_model',
  'volume',
  'connection_type',
  'flow_capacity',
  'flow_rate',
  'max_temperature',
  'max_pressure',
  'diameter',
  'material',
  'accuracy_class',
  'protection_class',
  'other_characteristics',
] as const satisfies readonly (keyof Item)[];
export const fields = ['name', 'position', 'quantity', 'unit', ...attributes] as const;
export type Field = (typeof fields)[number];
export const baseLabels = {
  name: 'Наименование',
  position: 'Позиция в таблице',
  quantity: 'Количество',
  unit: 'Единица',
};

/**
 * Подготовь форму позиции на текущей ревизии листа.
 *
 * @param page — номер физического листа с единицы.
 * @param revision — рабочая ревизия документа.
 * @param item — существующая позиция. Без неё форма создаётся для новой строки.
 * @returns форма с пустыми полями вместо прочерков и исходной привязкой к скану.
 */
export function startDraft(page: number, revision: number, item?: Item): Draft {
  return {
    page,
    revision,
    item_id: item?.id ?? 'manual-' + crypto.randomUUID(),
    new_item: !item,
    values: Object.fromEntries(
      fields.map((f) => [f, item?.[f] === missing ? '' : (item?.[f] ?? '')]),
    ),
    marker: item?.source_y ?? null,
    manual_x: null,
  };
}

/**
 * Преобразуй значения формы в позицию для предпросмотра и сохранения.
 *
 * @param draft — текущий ввод, включая ручную привязку.
 * @param previous — сохранённая позиция для наследования служебных полей.
 * @returns позиция с нормализованными полями и координатами подсветки.
 */
export function toItem(draft: Draft, previous?: Item): Item {
  const values = Object.fromEntries(
    fields.map((field) => [field, draft.values[field]?.trim() || missing]),
  ) as Record<Field, string>;
  return {
    ...{
      id: draft.item_id,
      page: draft.page,
      origin: 'operator' as const,
      edited: false,
      from_previous: false,
      to_next: false,
    },
    ...previous,
    ...values,
    ...(previous?.origin === 'luna' ? { edited: true } : {}),
    ...(previous?.quantity !== values.quantity ? { quantity_raw: null } : {}),
    source_y: draft.marker,
    ...(draft.manual_x != null
      ? {
          source_start_y: null,
          source_end_y: null,
          source_left_x: Math.max(0, draft.manual_x - 3),
          source_right_x: Math.min(100, draft.manual_x + 3),
        }
      : {}),
  };
}

/**
 * Построй прямоугольник подсветки по привязке позиции.
 *
 * @param item — позиция с координатами в процентах от размеров скана.
 * @returns прямоугольник в процентах или null, если привязки недостаточно.
 */
export function band(item: Item) {
  const {
    source_y: y,
    source_left_x: left,
    source_right_x: right,
    source_start_y: start,
    source_end_y: end,
  } = item;
  if (y == null || left == null || right == null || left >= right) return null;
  const span = start != null && end != null && start <= y && end >= y && start < end;
  const top = span ? start : Math.max(0, y - 1.3);
  const bottom = span ? end : Math.min(100, y + 1.3);
  return { top, left, width: right - left, height: bottom - top };
}

/**
 * Выбери подпись состояния листа для переключателя.
 *
 * @param page — рабочее состояние листа с отметкой оператора.
 * @returns подпись с приоритетом подтверждения над итогом распознавания.
 */
export function pageStatus(page: PageInfo) {
  if (page.checked) return 'Проверен';
  if (page.status === 'pending') return 'Ждёт распознавания';
  if (page.status === 'error') return 'Нужен повтор';
  return page.items.length ? 'Есть позиции' : 'Нет позиций';
}
