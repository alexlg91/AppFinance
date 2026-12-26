/* Verrouillage après inactivité.
   Le SERVEUR fait autorité : passé le délai, il supprime la session et exige le mot de passe, quoi que fasse le navigateur.
   Ici : on détecte l'activité réelle, on la signale (sans quoi le serveur verrouille), et on masque l'écran à l'échéance.
   L'activité est partagée entre les onglets, qui utilisent la même session. */
import { api } from './api.js';
import { h } from './ui.js';
import { lockAction } from './logic.js';

const ACTIVITY = 'banque-activity';   // horodatage de la dernière activité, tous onglets confondus
const LOCK = 'banque-lock';           // « instant:debut » puis « instant:fin » : prévient les autres onglets
const RETRY = 3000;

const read = (key) => { try { return localStorage.getItem(key); } catch { return null; } };
const write = (key, value) => { try { localStorage.setItem(key, value); } catch { /* stockage indisponible */ } };

/** isProtected / minutes : lus à chaque contrôle (réglage pris en compte immédiatement). onLocked : avant le rechargement. */
export function createLock({ isProtected, minutes, onLocked }) {
  let last = Date.now();
  let sent = last;
  let locked = false;
  let pointer = '';
  write(ACTIVITY, String(last));

  const lastActivity = () => Math.min(Date.now(), Math.max(last, Number(read(ACTIVITY)) || 0));

  function check() {
    if (locked || !isProtected()) return;
    const now = Date.now();
    const action = lockAction(now, lastActivity(), sent, minutes());
    if (action === 'lock') lock();
    else if (action === 'signal') {
      sent = now;
      api.activity().catch(() => { /* hors ligne : nouvel essai à la prochaine activité ; 401 : géré par api.js */ });
    }
  }

  function onActivity(event) {
    if (event.type === 'mousemove' || event.type === 'dragover') {   // émis aussi sans mouvement réel (défilement, survol immobile)
      const position = `${event.screenX},${event.screenY}`;
      if (position === pointer) return;
      pointer = position;
    }
    check();                       // AVANT d'enregistrer : le geste qui réveille le PC ne doit pas annuler l'échéance
    if (locked) return;
    const now = Date.now();
    if (now - last >= 500) { last = now; write(ACTIVITY, String(now)); }
  }

  /** Masque tout de suite et retire les données de la page. */
  function cover() {
    locked = true;
    for (const dialog of document.querySelectorAll('dialog')) { if (dialog.open) dialog.close(); dialog.replaceChildren(); }
    document.getElementById('toasts').replaceChildren();
    document.getElementById('app').remove();
    document.body.append(h('section', { class: 'login', id: 'lock-screen', role: 'alert' },
      h('div', { class: 'login-card' }, h('h1', null, '🔒 Verrouillé'), h('p', { class: 'muted' }, 'Fermeture de la session…'))));
  }

  /** Ferme la session côté serveur ; hors ligne, l'écran reste masqué et on réessaie. */
  async function closeSession() {
    try { await api.logout(); } catch { setTimeout(closeSession, RETRY); return; }
    write(LOCK, `${Date.now()}:fin`);
    location.reload();
  }

  function lock({ manual = false } = {}) {
    if (locked) return;
    cover();
    onLocked(manual);
    write(LOCK, `${Date.now()}:debut`);
    closeSession();
  }

  window.addEventListener('storage', (event) => {      // un autre onglet a verrouillé
    if (event.key !== LOCK || !event.newValue || !isProtected()) return;
    if (event.newValue.endsWith(':fin')) { location.reload(); return; }
    if (locked) return;
    cover();
    setTimeout(closeSession, 10000);                   // l'autre onglet a été fermé avant d'avoir terminé
  });
  for (const type of ['mousemove', 'dragover', 'pointerdown', 'keydown', 'input', 'wheel', 'touchstart', 'touchmove']) {
    document.addEventListener(type, onActivity, { capture: true, passive: true });
  }
  // Retour de veille, d'arrière-plan ou de l'historique : contrôle immédiat, sans attendre la minuterie.
  document.addEventListener('visibilitychange', check);
  window.addEventListener('focus', check);
  window.addEventListener('pageshow', check);
  setInterval(check, 1000);

  return { lock };
}
