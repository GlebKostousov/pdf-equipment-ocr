<script lang="ts">
  import { page } from '$app/state';
  import ReviewScreen from '#lib/ReviewScreen.svelte';
</script>

<svelte:head><title>Проверка документа · Спецификация из PDF</title></svelte:head>
{#if page.params.id}{#key page.params.id}<ReviewScreen
      documentId={page.params.id}
    />{/key}{/if}
