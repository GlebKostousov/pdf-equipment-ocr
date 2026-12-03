<script lang="ts">
  import { resolve } from '$app/paths';
  import { beforeNavigate } from '$app/navigation';
  import { onDestroy, tick, untrack } from 'svelte';
  import {
    api,
    message,
    RequestError,
    type Draft,
    type Item,
    type Snapshot,
  } from './api';
  import {
    baseLabels,
    missing,
    pageStatus,
    startDraft,
    toItem,
    type Field,
  } from './equipment';
  import Scan from './Scan.svelte';
  import ItemEditor from './ItemEditor.svelte';

  let { initial }: { initial: Snapshot } = $props();
  // Начальное состояние одной открытой версии. Другой документ создаёт новый компонент.
  const snapshot = untrack(() => initial);
  let doc = $state(snapshot.document),
    pages = $state(snapshot.pages);
  const labels: Record<string, string> = { ...baseLabels, ...snapshot.attributes };
  const pending = snapshot.pages.find(
    (p) => p.status !== 'completed' && p.observed_items != null,
  );
  const first =
    pending ??
    snapshot.pages.find((p) => p.page === snapshot.draft?.page) ??
    snapshot.pages.find((p) => p.items.length) ??
    snapshot.pages[0];
  let number = $state(first?.page ?? 1);
  let page = $derived(pages.find((p) => p.page === number));
  let marked = $state<string[]>([]);
  let readingPage = $state<number | null>(
    snapshot.document.status === 'failed' ? null : (pending?.page ?? null),
  );
  let readingNote = $state('');
  let selected = $state<string | null>(
    snapshot.draft?.item_id ?? first?.items[0]?.id ?? null,
  );
  const initialItem = first?.items.find((i) => i.id === selected);
  let form = $state<Draft | null>(
    snapshot.draft ??
      (initialItem
        ? startDraft(initialItem.page, snapshot.document.revision, initialItem)
        : null),
  );
  let dirty = $state(!!snapshot.draft),
    saving = $state(false),
    draftNote = $state(snapshot.draft ? 'Восстановлен черновик позиции.' : ''),
    error = $state('');
  let draftSaved = $state(!!snapshot.draft);
  let draftToken = snapshot.draft?.draft_token ?? null;
  let conflict = $state(false);
  let timer: ReturnType<typeof setTimeout>;
  let writes: Promise<void> = Promise.resolve(),
    generation = 0;
  let scanStatus = $state<'loading' | 'ready' | 'error'>('loading'),
    locating = $state(false),
    scan = $state<Scan>();
  let editor = $state<ItemEditor>();
  const active = $derived(page?.items.find((i) => i.id === selected));
  const preview = $derived(form && dirty ? toItem(form, active) : null);
  const displayItems = $derived(
    page
      ? preview
        ? [...page.items.filter((i) => i.id !== preview.id), preview]
        : page.items
      : [],
  );
  const remaining = $derived(doc.total - doc.checked);
  const canEdit = $derived(doc.actions?.includes('review') ?? false);
  const locked = $derived(saving || !canEdit || readingPage !== null);
  const blocked = $derived(locked || dirty);
  const canReread = $derived(
    canEdit ||
      (doc.status === 'failed' &&
        page?.status !== 'completed' &&
        page?.observed_items != null),
  );
  let original = $derived(page?.observed_items?.find((i) => i.id === selected));
  function start(item: Item | null) {
    selected = item?.id ?? null;
    form = item ? startDraft(number, doc.revision, item) : null;
    dirty = false;
    draftToken = null;
    conflict = false;
    draftSaved = false;
    draftNote = '';
    locating = false;
    error = '';
  }
  function cancelTimer() {
    clearTimeout(timer);
    generation++;
  }
  // Записи черновика идут последовательно. Только свежая редакция обновляет подпись формы.
  function queueDraft() {
    if (!form || !dirty) return;
    clearTimeout(timer);
    const seq = ++generation,
      payload = $state.snapshot(form);
    timer = setTimeout(() => {
      writes = writes.then(async () => {
        if (seq !== generation) return;
        try {
          const saved = await api.saveDraft(doc.id, {
            ...payload,
            draft_token: draftToken,
          });
          draftToken = saved.draft_token ?? null;
          if (seq === generation) {
            draftSaved = true;
            draftNote =
              'Черновик сохранён. Чтобы применить изменения, сохраните позицию.';
          }
        } catch (err) {
          if (seq === generation) {
            draftSaved = false;
            conflict = err instanceof RequestError && err.status === 409;
            draftNote = 'Черновик не сохранён. ' + message(err);
          }
        }
      });
    }, 450);
  }
  function changed() {
    dirty = true;
    draftSaved = false;
    draftNote = 'Сохраняем черновик…';
    queueDraft();
  }
  function edit(field: Field, value: string) {
    if (form) {
      form.values[field] = value;
      changed();
    }
  }
  async function locate() {
    locating = !locating;
    if (locating) {
      await tick();
      scan?.focusPoint();
    }
  }
  function setPoint(x: number, y: number) {
    if (form && !saving) {
      form.marker = y;
      form.manual_x = x;
      locating = false;
      editor?.focusName();
      changed();
    }
  }
  onDestroy(cancelTimer);
  beforeNavigate((nav) => {
    if (saving) {
      nav.cancel();
      return;
    }
    if (dirty && !draftSaved) {
      if (nav.willUnload) {
        nav.cancel();
        return;
      }
      nav.cancel();
      draftNote = 'Дождитесь сохранения черновика или отмените правки перед выходом.';
    }
  });
  async function leave() {
    if (saving) return false;
    if (!dirty) return true;
    if (!window.confirm('Отменить правки этой позиции и удалить её черновик?'))
      return false;
    saving = true;
    cancelTimer();
    try {
      await writes;
      // Токен берём после завершения последней записи, чтобы удалить текущую версию формы.
      await api.clearDraft(doc.id, doc.revision, draftToken);
      start(active ?? null);
      return true;
    } catch (err) {
      error = message(err);
      conflict = err instanceof RequestError && err.status === 409;
      return false;
    } finally {
      saving = false;
    }
  }
  async function openPage(n: number) {
    const p = pages.find((p) => p.page === n);
    if (!p || n === number || !(await leave())) return;
    number = n;
    marked = [];
    scanStatus = 'loading';
    start(p.items[0] ?? null);
  }
  async function select(id: string) {
    if (selected === id) {
      scan?.center(id);
      return;
    }
    if (!(await leave())) return;
    const item = page?.items.find((i) => i.id === id);
    if (!item) return;
    start(item);
    await tick();
    scan?.center(id);
  }
  async function add() {
    if (locked || !(await leave())) return;
    form = startDraft(number, doc.revision);
    selected = form.item_id;
    changed();
    await tick();
    editor?.focusName();
  }
  /**
   * Сохрани рабочий список листа после завершения фоновой записи формы.
   *
   * @param items — полный список после добавления или удаления позиций.
   * @param checked — запрос подтверждения сохранённого состояния.
   * @param selectedAfter — позиция, к которой следует вернуться после записи.
   */
  async function savePage(
    items: Item[],
    checked: boolean,
    selectedAfter: string | null,
  ) {
    if (!page || locked) return;
    saving = true;
    error = '';
    cancelTimer();
    const updating = page;
    try {
      await writes;
      const updated = await api.savePage(doc.id, number, {
        revision: doc.revision,
        draft_token: draftToken,
        items,
        checked,
      });
      doc = updated;
      marked = marked.filter((id) => items.some((item) => item.id === id));
      const result = { ...updating, checked, items };
      const idx = pages.findIndex((p) => p.page === number);
      pages[idx] = result;
      start(items.find((i) => i.id === selectedAfter) ?? items[0] ?? null);
      // Сервер нормализует значения и происхождение строк. Берём записанный лист.
      try {
        const confirmed = await api.page(doc.id, number);
        pages[idx] = confirmed;
        start(
          confirmed.items.find((i) => i.id === selectedAfter) ??
            confirmed.items[0] ??
            null,
        );
      } catch {
        error =
          'Изменения записаны. Обновите страницу, чтобы сверить результат с сервером.';
      }
    } catch (err) {
      error = message(err);
      conflict = err instanceof RequestError && err.status === 409;
      if (dirty && !draftSaved && !conflict) queueDraft();
    } finally {
      saving = false;
    }
  }
  async function save(e: SubmitEvent) {
    e.preventDefault();
    if (!form || !page || !dirty) return;
    const item = toItem(form, active);
    const items = form.new_item
      ? [...page.items, item]
      : page.items.map((i) => (i.id === item.id ? item : i));
    await savePage(items, false, item.id);
  }
  async function remove() {
    if (!active || !page || blocked) return;
    if (window.confirm('Удалить позицию «' + active.name + '» с листа ' + number + '?'))
      await savePage(
        page.items.filter((i) => i.id !== active?.id),
        false,
        null,
      );
  }
  async function removeMarked() {
    if (!page || blocked || !marked.length) return;
    if (
      !window.confirm(`Удалить выбранные позиции (${marked.length}) с листа ${number}?`)
    )
      return;
    const remaining = page.items.filter((item) => !marked.includes(item.id));
    await savePage(remaining, false, selected);
  }
  async function reread() {
    if (!page || saving || dirty || readingPage !== null || !canReread) return;
    const target = number;
    if (
      !window.confirm(
        `Распознать лист ${target} заново? Успешный результат заменит все позиции этого листа, включая ручные правки, и снимет отметку проверки.`,
      )
    )
      return;
    saving = true;
    error = '';
    readingNote = '';
    try {
      doc = await api.rereadPage(doc.id, target, doc.revision);
      pages = pages.map((p) =>
        p.page === target ? { ...p, checked: false, status: 'pending' } : p,
      );
      marked = [];
      readingPage = target;
    } catch (err) {
      error = message(err);
      conflict = err instanceof RequestError && err.status === 409;
    } finally {
      saving = false;
    }
  }
  $effect(() => {
    const target = readingPage;
    if (target === null) return;
    const controller = new AbortController();
    let pollTimer: ReturnType<typeof setTimeout>;
    async function poll(target: number) {
      try {
        const current = await api.status(doc.id, controller.signal);
        if (controller.signal.aborted) return;
        if (current.status !== 'queued' && current.status !== 'processing') {
          const updated = await api.page(doc.id, target);
          if (controller.signal.aborted) return;
          pages = pages.map((p) => (p.page === updated.page ? updated : p));
          doc = current;
          if (number === updated.page) start(updated.items[0] ?? null);
          readingPage = null;
          readingNote =
            current.status === 'failed'
              ? ''
              : `Лист ${updated.page} распознан. Позиции обновлены.`;
          return;
        }
      } catch {
        if (controller.signal.aborted) return;
      }
      pollTimer = setTimeout(() => void poll(target), 1500);
    }
    void poll(target);
    return () => {
      controller.abort();
      clearTimeout(pollTimer);
    };
  });
  async function verifyPage() {
    if (!page || blocked || (!page.checked && scanStatus !== 'ready')) return;
    if (
      !window.confirm(
        page.checked
          ? 'Снять отметку проверки с листа ' + number + '?'
          : 'Подтвердить, что вы сверили лист ' + number + ' со сканом?',
      )
    )
      return;
    await savePage(page.items, !page.checked, selected);
  }
  async function bulk() {
    if (blocked || !remaining) return;
    saving = true;
    error = '';
    try {
      await writes;
      const p = await api.preview(doc.id);
      if (p.revision !== doc.revision)
        throw new RequestError(
          409,
          'Документ изменился. Обновите страницу и проверьте новую версию.',
        );
      if (p.unavailable_pages.length)
        throw new Error(
          'Нет сканов для листов ' +
            p.unavailable_pages.join(', ') +
            '. Восстановите сканы перед подтверждением.',
        );
      if (!p.pages.length) return;
      if (
        !window.confirm(
          'Подтвердить все оставшиеся листы (' +
            p.pages.length +
            ')? После этого можно будет скачать JSON.',
        )
      )
        return;
      doc = await api.verify(doc.id, p.revision);
      pages = pages.map((entry) =>
        p.pages.includes(entry.page) ? { ...entry, checked: true } : entry,
      );
      start(active ?? null);
    } catch (err) {
      error = message(err);
      conflict = err instanceof RequestError && err.status === 409;
    } finally {
      saving = false;
    }
  }
  async function download() {
    if (blocked || !doc.actions?.includes('download')) return;
    saving = true;
    error = '';
    try {
      const file = await api.download(doc.id);
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'equipment.json';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      error = message(err);
      conflict = err instanceof RequestError && err.status === 409;
    } finally {
      saving = false;
    }
  }
  async function abandon() {
    if (await leave()) start(active ?? page?.items[0] ?? null);
  }
</script>

<svelte:head><title>{doc.source} · Проверка спецификации</title></svelte:head>
<div class="review">
  <header class="review-head">
    <div>
      <h1>{doc.source}</h1>
      <p class="muted">
        Проверено листов {doc.checked} из {doc.total} · распознано {doc.completed} из {doc.total}
      </p>
    </div>
    <div class="inline">
      {#if doc.actions?.includes('verify_remaining') && remaining}<button
          disabled={blocked}
          onclick={bulk}
        >
          Подтвердить оставшиеся листы ({remaining})
        </button>{/if}
      <button
        class="primary"
        disabled={blocked || !doc.actions?.includes('download')}
        onclick={download}
      >
        Скачать JSON
      </button>
    </div>
  </header>
  {#if page}
    <div class="page-nav">
      <label>
        Лист документа
        <select
          value={number}
          disabled={saving}
          onchange={async (e) => {
            const el = e.currentTarget;
            await openPage(Number(el.value));
            el.value = String(number);
          }}
        >
          {#each pages as p (p.page)}<option value={p.page}>
              {p.page} из {doc.total} · {pageStatus(p)}
            </option>{/each}
        </select>
      </label>
      <button
        aria-label="Предыдущий лист"
        disabled={number <= 1 || saving}
        onclick={() => openPage(number - 1)}
      >
        ←
      </button>
      <button
        aria-label="Следующий лист"
        disabled={number >= doc.total || saving}
        onclick={() => openPage(number + 1)}
      >
        →
      </button>
      <button
        disabled={blocked || (!page.checked && scanStatus !== 'ready')}
        onclick={verifyPage}
      >
        {page.checked ? 'Снять отметку проверки' : 'Отметить лист проверенным'}
      </button>
      <button
        disabled={saving || dirty || readingPage !== null || !canReread}
        onclick={reread}
      >
        Отправить на проверку
      </button>
    </div>
    {#if readingPage !== null}<p role="status">Распознаём лист {readingPage}…</p>
    {:else if readingNote}<p role="status">{readingNote}</p>{/if}
    {#if doc.status === 'failed'}<p class="error" role="alert">
        {doc.error || 'Повторное распознавание не удалось.'} Прежние позиции сохранены.
      </p>{/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    {#if dirty}<p class="draft-note" role="status">
        {draftNote ||
          'Сохраните изменения перед проверкой листа.'}{#if !draftSaved && draftNote.startsWith('Черновик не сохранён')}
          <button onclick={changed} disabled={saving}>
            Повторить сохранение черновика
          </button>{/if}
      </p>{/if}
    {#if conflict}<p>
        <a
          href={resolve('/documents/[id]/review', { id: doc.id })}
          target="_blank"
          rel="noopener noreferrer"
        >
          Открыть актуальную версию в новой вкладке
        </a>
      </p>{/if}
    <div class="review-grid">
      {#key number}<Scan
          bind:this={scan}
          id={doc.id}
          {number}
          items={displayItems}
          {selected}
          {locating}
          onpoint={setPoint}
          onstatus={(value) => (scanStatus = value)}
          onselect={select}
        />{/key}
      <section class="positions card" aria-labelledby="positions-title">
        <div class="section-head">
          <h2 id="positions-title">Оборудование на листе</h2>
          <div class="inline">
            {#if marked.length}<button disabled={blocked} onclick={removeMarked}>
                Удалить выбранные ({marked.length})
              </button>{/if}
            <button disabled={locked} onclick={add}>Добавить позицию</button>
          </div>
        </div>
        {#if page.items.length}<table>
            <caption class="sr-only">Позиции оборудования на листе {number}</caption>
            <thead>
              <tr>
                <th scope="col"><span class="sr-only">Выбор</span></th>
                <th>Поз.</th>
                <th>Наименование</th>
                <th>Количество</th>
              </tr>
            </thead>
            <tbody>
              {#each page.items as item (item.id)}<tr
                  class:chosen={selected === item.id}
                >
                  <td>
                    <input
                      type="checkbox"
                      value={item.id}
                      bind:group={marked}
                      disabled={locked}
                      aria-label={'Выбрать: ' + item.name}
                    />
                  </td>
                  <td>{item.position}</td>
                  <td>
                    <button
                      class="text-btn"
                      aria-pressed={selected === item.id}
                      onclick={() => select(item.id)}
                    >
                      {item.name}
                    </button>
                  </td>
                  <td>{item.quantity} {item.unit === missing ? '' : item.unit}</td>
                </tr>{/each}
            </tbody>
          </table>{:else}<p class="empty">
            На листе пока нет позиций. Сверьте его со сканом и добавьте пропущенное
            оборудование.
          </p>{/if}
        {#if page.rejected}<p>
            При проверке данных отклонено строк: {page.rejected}.
          </p>{/if}
        <details>
          <summary>Исходные находки распознавания</summary>
          {#if page.observed_items == null}<p>
              Исходные находки этого листа не сохранились.
            </p>
          {:else if !page.observed_items.length}<p>
              Распознавание не нашло оборудования.
            </p>
          {:else}<ul>
              {#each page.observed_items as obs (obs.id)}<li>
                  {obs.position} · {obs.name} · {obs.quantity_raw || obs.quantity}
                  {obs.unit === missing ? '' : obs.unit}
                </li>{/each}
            </ul>{/if}
        </details>
        {#if form}
          <ItemEditor
            bind:this={editor}
            {form}
            {active}
            {original}
            {labels}
            saving={locked}
            {dirty}
            {locating}
            scanReady={scanStatus === 'ready'}
            {edit}
            {save}
            {locate}
            {remove}
            {abandon}
          />
        {/if}
      </section>
    </div>
  {:else}<p role="status">В документе пока нет листов для проверки.</p>{/if}
</div>
