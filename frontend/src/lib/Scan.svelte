<script lang="ts">
  import { tick } from 'svelte';
  import { band } from './equipment';
  import { api, type Item } from './api';

  let {
    id,
    number,
    items,
    selected,
    locating,
    onpoint,
    onstatus,
    onselect,
  }: {
    id: string;
    number: number;
    items: Item[];
    selected: string | null;
    locating: boolean;
    onpoint: (x: number, y: number) => void;
    onstatus: (value: 'ready' | 'loading' | 'error') => void;
    onselect: (id: string) => void;
  } = $props();
  let zoom = $state(100),
    retry = $state(0),
    scanState = $state<'loading' | 'ready' | 'error'>('loading');
  let stage: HTMLDivElement, image: HTMLImageElement;
  let pointInput = $state<HTMLInputElement>();
  /** Переведи фокус на поле ручной привязки. */
  export function focusPoint() {
    pointInput?.focus();
  }
  let x = $state(50),
    y = $state(50);
  const marks = $derived(
    items.flatMap((item) => {
      const b = band(item);
      return b ? [{ id: item.id, name: item.name, ...b }] : [];
    }),
  );
  const unlocated = $derived(items.length - marks.length);
  /**
   * Прокрути скан к центру подсветки после загрузки изображения.
   *
   * @param id — позиция, выбранная в списке.
   */
  export function center(id: string | null) {
    const b = marks.find((mark) => mark.id === id);
    if (!b || !stage || !image?.naturalWidth) return;
    stage.scrollTo(
      (image.clientWidth * (b.left + b.width / 2)) / 100 - stage.clientWidth / 2,
      (image.clientHeight * (b.top + b.height / 2)) / 100 - stage.clientHeight / 2,
    );
  }
  function report(v: typeof scanState) {
    scanState = v;
    onstatus(v);
    if (v === 'ready') center(selected);
  }
  /**
   * Измени масштаб, сохранив центр видимой области.
   *
   * @param delta — изменение масштаба в процентных пунктах.
   */
  async function changeZoom(delta: number) {
    const px = (stage.scrollLeft + stage.clientWidth / 2) / stage.scrollWidth,
      py = (stage.scrollTop + stage.clientHeight / 2) / stage.scrollHeight;
    zoom += delta;
    await tick();
    stage.scrollTo(
      stage.scrollWidth * px - stage.clientWidth / 2,
      stage.scrollHeight * py - stage.clientHeight / 2,
    );
  }
  function point(e: MouseEvent) {
    const r = image.getBoundingClientRect();
    onpoint(
      Math.max(0, Math.min(100, ((e.clientX - r.left) * 100) / r.width)),
      Math.max(0, Math.min(100, ((e.clientY - r.top) * 100) / r.height)),
    );
  }
</script>

<section class="scan card" aria-labelledby="scan-title">
  <div class="section-head">
    <h2 id="scan-title">Исходный скан</h2>
    <div class="inline">
      <button
        aria-label="Уменьшить масштаб"
        disabled={zoom <= 75}
        onclick={() => changeZoom(-25)}
      >
        −
      </button>
      <output aria-label="Масштаб">{zoom}%</output>
      <button
        aria-label="Увеличить масштаб"
        disabled={zoom >= 250}
        onclick={() => changeZoom(25)}
      >
        +
      </button>
    </div>
  </div>
  {#if scanState === 'error'}<p class="error" role="alert">
      Скан не загрузился. Повторите загрузку перед проверкой листа.
    </p>
    <button
      onclick={() => {
        report('loading');
        retry++;
      }}
    >
      Повторить загрузку скана
    </button>{/if}
  {#if scanState === 'loading'}<p role="status">Загружаем скан листа {number}…</p>{/if}
  {#if locating && scanState === 'ready'}<p>
      Нажмите на нужную строку скана или укажите её координаты в процентах.
    </p>
    <div class="coordinates">
      <label>
        Слева, %
        <input
          type="number"
          min="0"
          max="100"
          step="any"
          bind:this={pointInput}
          bind:value={x}
        />
      </label>
      <label>
        Сверху, %
        <input type="number" min="0" max="100" step="any" bind:value={y} />
      </label>
      <button
        disabled={!(x >= 0 && x <= 100 && y >= 0 && y <= 100)}
        onclick={() => onpoint(x, y)}
      >
        Применить точку
      </button>
    </div>{/if}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (Область скана прокручивается стрелками с клавиатуры.) -->
  <div
    class="scan-stage"
    role="region"
    aria-label="Скан, прокручиваемая область"
    tabindex="0"
    bind:this={stage}
    hidden={scanState === 'error'}
  >
    <div class="scan-sheet" style:width={zoom + '%'}>
      <img
        bind:this={image}
        alt={'Оригинал, лист ' + number}
        src={api.scanUrl(id, number) + (retry ? '?retry=' + retry : '')}
        onload={() => report('ready')}
        onerror={() => report('error')}
      />
      {#if scanState === 'ready'}{#each marks as mark (mark.id)}
          <button
            class="band"
            class:active={mark.id === selected}
            aria-label={'Строка на скане: ' + mark.name}
            style:left={mark.left + '%'}
            style:top={mark.top + '%'}
            style:width={mark.width + '%'}
            style:height={mark.height + '%'}
            onclick={() => onselect(mark.id)}
          ></button>
        {/each}{#if locating}<button
            tabindex="-1"
            class="pick"
            aria-label="Указать место на скане мышью"
            onclick={point}
          ></button>{/if}{/if}
    </div>
  </div>
  {#if scanState === 'ready' && unlocated}<p class="muted">
      У {unlocated} из {items.length} позиций нет точной привязки. Откройте позицию, чтобы
      указать место на скане.
    </p>{/if}
</section>
