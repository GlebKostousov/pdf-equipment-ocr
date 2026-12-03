<script lang="ts">
  import { page } from '$app/state';
  import Documents from '#lib/Documents.svelte';
</script>

<svelte:head><title>Документы · Спецификация из PDF</title></svelte:head>
{#key page.url.searchParams.get('document')}<Documents
    current={page.url.searchParams.get('document')}
  />{/key}
