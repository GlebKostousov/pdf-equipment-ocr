/** Сохрани первую страницу каталога для возврата из проверки. */
import { createContext } from 'svelte';
import { api } from './api';

type DocumentList = Awaited<ReturnType<typeof api.documents>>;
const [useCatalog, setCatalog] = createContext<ReturnType<typeof createCatalog>>();
export { useCatalog };

/** Передай общий каталог дочерним экранам через контекст Svelte. */
export function provideCatalog() {
  return setCatalog(createCatalog());
}

/**
 * Покажи сохранённую первую страницу сразу и обнови её одним общим запросом.
 *
 * @param fetchPage — загрузчик страницы с размером выборки и курсором.
 * @returns чтение сохранённой первой страницы и загрузка свежих страниц по курсору.
 */
export function createCatalog(fetchPage = api.documents) {
  let first: DocumentList | undefined;
  let active: Promise<DocumentList> | undefined;
  const pageSize = 25;
  return {
    cached: () => first,
    read(after?: string) {
      if (after) return fetchPage(pageSize, after);
      if (!active)
        active = fetchPage(pageSize)
          .then((result) => {
            first = result;
            return result;
          })
          .finally(() => {
            active = undefined;
          });
      return active;
    },
  };
}
