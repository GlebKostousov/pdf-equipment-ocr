<script lang="ts">
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { onMount } from 'svelte';
  import { api, message, RequestError, type Snapshot } from './api';
  import Review from './Review.svelte';
  let { documentId }: { documentId: string } = $props();
  let snapshot = $state.raw<Snapshot>(),
    error = $state('');
  const controller = new AbortController();
  async function load() {
    error = '';
    try {
      snapshot = await api.snapshot(documentId, controller.signal);
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof RequestError && err.code === 'review_unavailable') {
        await goto(resolve(`/?document=${encodeURIComponent(documentId)}`), {
          replaceState: true,
        });
      } else error = message(err);
    }
  }
  onMount(() => {
    void load();
    return () => controller.abort();
  });
</script>

{#if snapshot}<Review initial={snapshot} />
{:else if error}<div class="cabinet">
    <h1>Проверка документа</h1>
    <p role="alert" class="error">{error}</p>
    <button onclick={load}>Повторить загрузку</button>
  </div>
{:else}<div class="cabinet" role="status">Загружаем документ и позиции…</div>{/if}
