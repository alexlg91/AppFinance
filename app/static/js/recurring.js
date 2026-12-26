/* Volet « Dépenses habituelles » : modèles à glisser sur un mois (ou bouton « Ajouter au mois… »).
   Le modèle n'est jamais modifié par un ajout ; c'est le serveur qui crée la transaction. */
import { api } from './api.js';
import { state, userCategories, categoryColor } from './store.js';
import { h, field, fmtMoney, toast, errorMessage } from './ui.js';
import { MONTHS, upcomingMonths } from './logic.js';

const OPEN = 'banque-recurring-open';
const WIDE = '(min-width: 1100px)';

/** onApply(modèle, année, mois) ; onDrag(modèle | null) au début et à la fin d'un glisser. */
export function createRecurring({ onApply, onDrag, onToggle }) {
  let editing = null;       // id du modèle en cours de modification, 'new' pour un ajout
  let picking = null;       // id du modèle dont on choisit le mois
  let open = matchMedia(WIDE).matches;
  try { const saved = localStorage.getItem(OPEN); if (saved !== null) open = saved === '1'; } catch { /* stockage indisponible */ }

  const body = h('div', { class: 'rec-body', id: 'rec-body' });
  const handle = h('button', { class: 'rec-handle', type: 'button', 'aria-controls': 'rec-body', onClick: () => setOpen(!open) });
  const el = h('aside', { class: 'rec-panel', 'aria-label': 'Dépenses habituelles' }, handle, body);

  function setOpen(value, save = true) {
    open = value;
    if (save) try { localStorage.setItem(OPEN, open ? '1' : '0'); } catch { /* stockage indisponible */ }
    body.hidden = !open;
    el.className = `rec-panel ${open ? 'open' : ''}`;
    handle.setAttribute('aria-expanded', String(open));
    handle.replaceChildren(h('span', null, open ? '▸ Replier' : '🔁 Dépenses habituelles'));
    onToggle(open);
  }

  async function save(action, message) {
    try {
      state.recurring = (await action()).recurring;
      editing = null;
      render();
      toast(message);
    } catch (err) { toast(errorMessage(err), { type: 'error' }); }
  }

  function form(rec) {
    const names = state.accounts.map((a) => a.name);
    const cats = userCategories();
    const name = h('input', { type: 'text', maxLength: 200, required: true, placeholder: 'Ex : Loyer' });
    const amount = h('input', { type: 'number', min: '0.01', step: '0.01', required: true, inputMode: 'decimal' });
    const day = h('input', { type: 'number', min: '1', max: '31', step: '1', required: true, inputMode: 'numeric' });
    const category = h('select', null, ...cats.map((c) => h('option', { value: c }, c)));
    const account = h('select', null, ...names.map((n) => h('option', { value: n }, n)));
    name.value = rec ? rec.name : '';
    amount.value = rec ? String(rec.amount) : '';
    day.value = rec ? String(rec.day) : '1';
    if (rec && cats.includes(rec.category)) category.value = rec.category;
    if (rec && names.includes(rec.account)) account.value = rec.account;

    return h('form', {
      class: 'rec-form',
      onKeydown: (e) => { if (e.key === 'Escape') { editing = null; render(); } },
      onSubmit: async (e) => {
        e.preventDefault();
        const button = e.submitter;
        if (button) button.disabled = true;
        const data = { name: name.value, amount: parseFloat(amount.value), category: category.value, account: account.value, day: parseInt(day.value, 10) };
        await save(() => (rec ? api.updateRecurring(rec.id, data) : api.createRecurring(data)),
          rec ? 'Dépense habituelle modifiée.' : 'Dépense habituelle ajoutée.');
        if (button) button.disabled = false;
      },
    },
      field('Nom', name),
      h('div', { class: 'rec-pair' }, field('Montant (€)', amount), field('Jour du mois', day)),
      field('Catégorie', category), field('Compte', account),
      h('div', { class: 'edit-actions' },
        h('button', { class: 'btn primary', type: 'submit' }, '💾 Enregistrer'),
        h('button', { class: 'btn', type: 'button', onClick: () => { editing = null; render(); } }, 'Annuler')));
  }

  function monthPicker(rec) {
    const [now] = upcomingMonths();
    const month = h('select', { 'aria-label': 'Mois' }, ...MONTHS.map((m, i) => h('option', { value: String(i + 1) }, m)));
    const year = h('select', { 'aria-label': 'Année' }, ...state.years.map((y) => h('option', { value: String(y) }, y)));
    month.value = String(now.month);
    year.value = String(now.year);
    return h('form', {
      class: 'rec-picker',
      onSubmit: (e) => { e.preventDefault(); picking = null; render(); onApply(rec, +year.value, +month.value); },
    }, month, year, h('button', { class: 'btn primary small', type: 'submit' }, 'Ajouter'));
  }

  function card(rec) {
    if (editing === rec.id) return form(rec);
    const missing = !state.accounts.some((a) => a.name === rec.account) ? 'Compte supprimé'
      : !userCategories().includes(rec.category) ? 'Catégorie supprimée' : '';
    const node = h('div', {
      class: 'rec-card', draggable: true, title: 'Glissez cette dépense sur un mois',
      onDragstart: (e) => {
        e.dataTransfer.effectAllowed = 'copy';
        e.dataTransfer.setData('text/plain', rec.name);     // exigé par Firefox pour démarrer le glisser
        onDrag(rec);
      },
      onDragend: () => onDrag(null),
    },
      h('div', { class: 'rec-line' }, h('b', { class: 'rec-name' }, rec.name), h('b', { class: 'neg num' }, fmtMoney(rec.amount))),
      h('div', { class: 'rec-info' },
        h('span', { style: { color: categoryColor(rec.category), fontWeight: 700 } }, rec.category), ` · ${rec.account} · le ${rec.day}`),
      missing && h('div', { class: 'form-error' }, `⚠ ${missing} : modifiez cette dépense.`),
      h('div', { class: 'rec-actions' },
        h('button', { class: 'btn small', type: 'button', onClick: () => { picking = picking === rec.id ? null : rec.id; render(); } }, '➕ Ajouter au mois…'),
        h('button', { class: 'btn ghost small', type: 'button', title: 'Modifier', 'aria-label': `Modifier ${rec.name}`, onClick: () => { editing = rec.id; render(); } }, '✏️'),
        h('button', {
          class: 'btn ghost small', type: 'button', title: 'Supprimer', 'aria-label': `Supprimer ${rec.name}`,
          onClick: () => {
            if (!confirm(`Supprimer la dépense habituelle « ${rec.name} » ?\nLes transactions déjà créées sont conservées.`)) return;
            save(() => api.deleteRecurring(rec.id), 'Dépense habituelle supprimée.');
          },
        }, '🗑️')),
      picking === rec.id && monthPicker(rec));
    return node;
  }

  function render() {
    body.replaceChildren(
      h('h3', null, '🔁 Dépenses habituelles'),
      h('p', { class: 'muted rec-help' }, 'Glissez une dépense sur un mois de la liste pour l’y ajouter.'),
      ...state.recurring.map(card),
      state.recurring.length ? '' : h('div', { class: 'empty' }, 'Aucune dépense habituelle pour le moment.'),
      editing === 'new' ? form(null)
        : h('button', { class: 'btn', type: 'button', onClick: () => { editing = 'new'; render(); } }, '➕ Nouvelle dépense habituelle'));
  }

  setOpen(open, false);
  return { el, render };
}
