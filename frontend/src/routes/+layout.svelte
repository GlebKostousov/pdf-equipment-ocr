<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import '../app.css';
  import { provideCatalog } from '#lib/data.ts';
  provideCatalog();
  let { children } = $props();
</script>

<a class="skip" href="#content">Перейти к содержимому</a>
<header class="topbar">
  <nav aria-label="Основная навигация">
    <a
      class="wordmark"
      href={resolve('/')}
      aria-label="Спецификация из PDF, к документам"
    >
      <span class="paper-mark" aria-hidden="true"></span>
      Спецификация
    </a>
    {#if page.params.id}<a href={resolve('/')} class="back">← Документы</a>{/if}
  </nav>
</header>
<main id="content" tabindex="-1">{@render children()}</main>
