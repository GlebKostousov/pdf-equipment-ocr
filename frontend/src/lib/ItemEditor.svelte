<script lang="ts">
  import type { Draft, Item } from './api';
  import { fields, type Field } from './equipment';

  let {
    form,
    active,
    original,
    labels,
    saving,
    dirty,
    locating,
    scanReady,
    edit,
    save,
    locate,
    abandon,
    remove,
  }: {
    form: Draft;
    active: Item | undefined;
    original: Item | undefined;
    labels: Record<string, string>;
    saving: boolean;
    dirty: boolean;
    locating: boolean;
    scanReady: boolean;
    edit: (field: Field, value: string) => void;
    save: (event: SubmitEvent) => void;
    locate: () => void;
    abandon: () => void;
    remove: () => void;
  } = $props();
  let nameInput = $state<HTMLInputElement>();
  export function focusName() {
    nameInput?.focus();
  }
</script>

<form class="editor" onsubmit={save}>
  <fieldset disabled={saving}>
    <legend>{form.new_item ? 'Новая позиция' : 'Редактирование позиции'}</legend>
    <label>
      Наименование
      <input
        bind:this={nameInput}
        value={form.values.name}
        required
        maxlength="4000"
        oninput={(e) => edit('name', e.currentTarget.value)}
      />
    </label>
    <div class="basic-fields">
      {#each ['position', 'quantity', 'unit'] as field (field)}<label>
          {labels[field]}
          <input
            value={form.values[field]}
            inputmode={field === 'quantity' ? 'decimal' : 'text'}
            required={field === 'quantity'}
            maxlength="4000"
            oninput={(e) => edit(field as Field, e.currentTarget.value)}
          />
        </label>{/each}
    </div>
    <details>
      <summary>Характеристики оборудования</summary>
      <div class="attributes">
        {#each fields.slice(4) as field (field)}<label>
            {labels[field]}
            <input
              value={form.values[field]}
              maxlength="4000"
              oninput={(e) => edit(field, e.currentTarget.value)}
            />
          </label>{/each}
      </div>
    </details>
    {#if original && active}{@const changedFields = fields.filter(
        (f) => active?.[f] !== original?.[f],
      )}{#if changedFields.length}<p class="muted">
          Исходные значения: {changedFields
            .map((f) => labels[f] + ' — ' + original?.[f])
            .join(', ')}.
        </p>{/if}{/if}
    <div class="actions">
      <button type="submit" class="primary" disabled={!dirty}>Сохранить позицию</button>
      <button
        type="button"
        disabled={!scanReady}
        aria-pressed={locating}
        onclick={locate}
      >
        Указать место на листе
      </button>
      {#if dirty}<button type="button" onclick={abandon}>
          Отменить правки
        </button>{:else}<button type="button" class="danger" onclick={remove}>
          Удалить позицию
        </button>{/if}
    </div>
  </fieldset>
</form>
