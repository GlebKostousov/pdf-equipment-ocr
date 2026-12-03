<script lang="ts">
  import { goto } from '$app/navigation';
  import { onMount } from 'svelte';
  import { api, message, type DocumentInfo } from './api';
  import { useCatalog } from './data';
  import { resolve } from '$app/paths';
  let { current }: { current: string | null } = $props();
  const catalog = useCatalog();
  const cached = catalog.cached();
  const labels = {
    queued: 'В очереди',
    processing: 'Распознаётся',
    failed: 'Нужен повтор',
    review: 'К проверке',
    ready: 'JSON готов',
  };
  const reviewable = (d: DocumentInfo) => d.actions?.includes('review');
  let rows = $state<DocumentInfo[]>(cached?.rows ?? []),
    listing = $state(true),
    cursor = $state<string | null>(cached?.next ?? null),
    listError = $state('');
  let file = $state<FileList>(),
    uploading = $state(false),
    uploadError = $state('');
  let job = $state<DocumentInfo | null>(null),
    jobError = $state(''),
    retrying = $state(false),
    tick = $state(0);
  async function load(append = false) {
    listing = true;
    listError = '';
    try {
      const result = await catalog.read(append ? (cursor ?? undefined) : undefined);
      rows = append ? [...rows, ...result.rows] : result.rows;
      cursor = result.next;
    } catch (err) {
      listError = message(err);
    } finally {
      listing = false;
    }
  }
  onMount(() => {
    void load();
  });
  $effect(() => {
    const id = current;
    void tick;
    if (!id) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      if (!id) return;
      try {
        const d = await api.status(id, controller.signal);
        if (controller.signal.aborted) return;
        job = d;
        jobError = '';
        if (reviewable(d)) {
          await goto(resolve('/documents/[id]/review', { id: d.id }), {
            replaceState: true,
          });
          return;
        }
        if (d.status !== 'failed') timer = setTimeout(() => void poll(), 1500);
        rows = rows.map((row) => (row.id === d.id ? d : row));
      } catch (err) {
        if (!controller.signal.aborted) jobError = message(err);
      }
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  });
  async function upload(e: SubmitEvent) {
    e.preventDefault();
    if (uploading || !file?.length) return;
    const data = new FormData();
    data.set('file', file[0]);
    uploading = true;
    uploadError = '';
    try {
      const d = await api.upload(data);
      await goto(
        reviewable(d)
          ? resolve('/documents/[id]/review', { id: d.id })
          : resolve(`/?document=${encodeURIComponent(d.id)}`),
      );
    } catch (err) {
      uploadError = message(err);
    } finally {
      uploading = false;
    }
  }
  async function retry() {
    if (!current || retrying) return;
    retrying = true;
    jobError = '';
    try {
      job = await api.retry(current);
      tick++;
    } catch (err) {
      jobError = message(err);
    } finally {
      retrying = false;
    }
  }
</script>

<div class="cabinet">
  <h1>Документы</h1>
  <section class="upload card" aria-labelledby="upload-title">
    <h2 id="upload-title">Распознать спецификацию</h2>
    <p id="file-help">
      Выберите строительный PDF до 100 МБ и 100 листов. Для распознавания сканы листов
      будут отправлены в OpenAI.
    </p>
    <form onsubmit={upload} class="upload-form">
      <label class="file-label">
        Исходный PDF
        <input
          type="file"
          name="file"
          accept=".pdf,application/pdf"
          aria-describedby="file-help"
          required
          bind:files={file}
          disabled={uploading}
        />
      </label>
      <button class="primary" disabled={uploading || !file?.length}>
        {uploading ? 'Загружаем…' : 'Распознать'}
      </button>
    </form>
    {#if uploadError}<p class="error" role="alert">{uploadError}</p>{/if}
  </section>
  {#if current}<section class="card" aria-labelledby="job-title">
      <h2 id="job-title">{job?.source ?? 'Распознавание PDF'}</h2>
      {#if job}<p role="status">
          {labels[job.status]} · распознано листов {job.completed} из {job.total}
        </p>
        <progress
          value={job.completed}
          max={job.total}
          aria-label="Распознанные листы"
        ></progress>
        {#if job.error}<p class="error">{job.error}</p>{/if}
        {#if job.actions?.includes('retry')}<button disabled={retrying} onclick={retry}>
            Повторить незавершённые листы
          </button>{/if}
      {:else if !jobError}<p role="status">Загружаем состояние документа…</p>{/if}
      {#if jobError}<p class="error" role="alert">{jobError}</p>
        <button onclick={() => tick++}>Обновить состояние</button>{/if}
    </section>{/if}
  <section class="library" aria-labelledby="library-title">
    <h2 id="library-title">Загруженные документы</h2>
    {#if rows.length}<ul class="document-list">
        {#each rows as row (row.id)}
          <li>
            <a
              href={reviewable(row)
                ? resolve('/documents/[id]/review', { id: row.id })
                : resolve(`/?document=${encodeURIComponent(row.id)}`)}
            >
              {row.source}
            </a>
            <span class="status" class:verified={row.status === 'ready'}>
              {labels[row.status]}
            </span>
            <span class="muted">{row.checked} из {row.total} листов проверено</span>
          </li>
        {/each}
      </ul>{:else if !listing && !listError}<p class="empty">
        Документов пока нет. Загрузите первый PDF для распознавания.
      </p>{/if}
    {#if listing}<p role="status">Загружаем документы…</p>{/if}
    {#if listError}<p class="error" role="alert">{listError}</p>
      <button onclick={() => load(rows.length > 0)}>Повторить загрузку списка</button>
    {:else if cursor}<button disabled={listing} onclick={() => load(true)}>
        Показать ещё
      </button>{/if}
  </section>
</div>
