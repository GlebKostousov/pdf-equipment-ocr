/** Вызывай HTTP API из кабинета по типам, сгенерированным из OpenAPI. */
import type { components } from './schema';

type Schemas = components['schemas'];
export type DocumentInfo = Schemas['Document'];
export type PageInfo = Schemas['Page'];
export type Item = Schemas['Item'];
export type Draft = Schemas['FormDraft'];
export type Snapshot = Schemas['ReviewSnapshot'];
type Preview = Schemas['BulkReviewPreview'];

const documents = '/api/documents';
const base = (id: string) => documents + '/' + encodeURIComponent(id);

/** Передай HTTP-статус и машинный код отказа обработчику формы. */
export class RequestError extends Error {
  /**
   * Сохрани ответ об ошибке для отображения и обработки конфликтов.
   *
   * @param status — HTTP-статус отказа.
   * @param text — сообщение для оператора.
   * @param code — код из ответа сервера, если он доступен.
   */
  constructor(
    readonly status: number,
    text: string,
    readonly code?: string,
  ) {
    super(text);
  }
}

/**
 * Отправь запрос и преобразуй отказ сервера в RequestError.
 *
 * @param url — адрес операции.
 * @param method — HTTP-метод.
 * @param body — JSON-данные или форма с PDF.
 * @param signal — отмена запроса при смене экрана.
 * @returns успешный ответ с телом и заголовками для вызывающего кода.
 * @throws RequestError при ошибочном HTTP-статусе.
 */
async function http(
  url: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
): Promise<Response> {
  const form = body instanceof FormData;
  const response = await fetch(url, {
    method,
    signal,
    headers: body && !form ? { 'Content-Type': 'application/json' } : undefined,
    body: form ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    const failure = await response.json().catch(() => null);
    throw new RequestError(
      response.status,
      typeof failure?.message === 'string'
        ? failure.message
        : 'Запрос не выполнен. Обновите данные и попробуйте ещё раз.',
      typeof failure?.code === 'string' ? failure.code : undefined,
    );
  }
  return response;
}
/**
 * Прочитай JSON из успешного ответа, если операция возвращает тело.
 *
 * @param url — адрес операции.
 * @param method — HTTP-метод.
 * @param body — данные операции.
 * @param signal — отмена запроса.
 * @returns данные по контракту операции либо undefined для ответа 204.
 */
async function request<T>(
  url: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await http(url, method, body, signal);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

/** Предоставь операции каталога, распознавания и проверки листов экрану оператора. */
export const api = {
  /**
   * Загрузи страницу каталога с курсором продолжения из заголовка.
   *
   * @param limit — максимум документов в ответе.
   * @param after — последний документ предыдущей страницы.
   * @returns документы и курсор следующей страницы, если она есть.
   */
  documents: async (limit: number, after?: string) => {
    const response = await http(
      documents +
        '?' +
        new URLSearchParams({ limit: String(limit), ...(after ? { after } : {}) }),
    );
    return {
      rows: (await response.json()) as DocumentInfo[],
      next: response.headers.get('X-Next-Cursor'),
    };
  },
  status: (id: string, signal: AbortSignal) =>
    request<DocumentInfo>(base(id), 'GET', undefined, signal),
  upload: (data: FormData) => request<DocumentInfo>(documents, 'POST', data),
  retry: (id: string) => request<DocumentInfo>(base(id) + '/retry', 'POST'),
  rereadPage: (id: string, no: number, revision: number) =>
    request<DocumentInfo>(base(id) + '/pages/' + no + '/reread', 'POST', { revision }),
  snapshot: (id: string, signal: AbortSignal) =>
    request<Snapshot>(base(id) + '/review', 'GET', undefined, signal),
  page: (id: string, no: number) => request<PageInfo>(base(id) + '/pages/' + no),
  savePage: (id: string, no: number, body: Schemas['PageReview']) =>
    request<DocumentInfo>(base(id) + '/pages/' + no + '/review', 'PUT', body),
  saveDraft: (id: string, draft: Draft) =>
    request<Draft>(base(id) + '/draft', 'PUT', draft),
  clearDraft: (id: string, rev: number, token: string | null) =>
    request<void>(
      base(id) +
        '/draft?' +
        new URLSearchParams({
          revision: String(rev),
          ...(token ? { draft_token: token } : {}),
        }),
      'DELETE',
    ),
  preview: (id: string) => request<Preview>(base(id) + '/verify-remaining/preview'),
  verify: (id: string, revision: number) =>
    request<DocumentInfo>(base(id) + '/verify-remaining', 'POST', { revision }),
  download: async (id: string) => (await http(base(id) + '/equipment.json')).blob(),
  scanUrl: (id: string, no: number) =>
    '/documents/' + encodeURIComponent(id) + '/page-' + no + '.jpg',
};

/**
 * Выбери понятное сообщение для ошибки запроса.
 *
 * @param error — исключение от клиента API или браузера.
 * @returns сообщение сервера или подсказка о восстановлении связи.
 */
export function message(error: unknown) {
  return error instanceof Error && !(error instanceof TypeError)
    ? error.message
    : 'Связь с сервисом прервалась. Проверьте подключение и повторите.';
}
