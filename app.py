import streamlit as st
import pandas as pd
import plotly.express as px
import datetime
import calendar
import json
import os
import hashlib
import re
import time
import streamlit.components.v1 as components

# ==========================================
# 1. CONFIGURATION DE LA PAGE & CSS
# ==========================================
st.set_page_config(page_title="Gestion Bancaire", layout="wide", page_icon="💰")

# Style CSS personnalisé pour interface compacte
st.markdown("""
<style>
    .block-container {
        padding-top: 1.8rem !important;
        padding-bottom: 1rem !important;
    }
    div:has(> .st-key-zone_surveillance) {
        position: absolute;
    }

    h1 {
        color: #E53E3E !important;
        border-bottom: 2px solid #E53E3E;
        padding-bottom: 4px;
        margin-bottom: 0.4rem !important;
        font-size: 1.6rem !important;
    }

    h2 {
        color: #FFFFFF !important;
        font-size: 1.15rem !important;
        margin-top: 0.2rem !important;
        margin-bottom: 0.3rem !important;
    }
    h3 {
        color: #FFFFFF !important;
        font-size: 1.05rem !important;
        margin-top: 0.2rem !important;
        margin-bottom: 0.2rem !important;
    }

    button[data-baseweb="tab"] {
        font-weight: bold;
        padding-top: 2px !important;
        padding-bottom: 2px !important;
    }
    button[aria-selected="true"] {
        color: #E53E3E !important;
        border-bottom-color: #E53E3E !important;
    }

    .stButton > button {
        border-radius: 6px;
        transition: all 0.2s ease-in-out;
    }

    div[data-testid="stExpander"], div[data-testid="stForm"] {
        border: 1px solid #E5E7EB !important;
        border-radius: 8px;
    }

    hr {
        margin: 0.4rem 0 !important;
        border-color: #E5E7EB !important;
    }

    /* Mois sur lesquels déposer une dépense habituelle */
    body[data-glisser] [class*="st-key-zone_mois_"] {
        outline: 1px dashed #9CA3AF;
        outline-offset: 4px;
        border-radius: 6px;
    }
    body[data-glisser] [class*="st-key-zone_mois_"][data-survol] {
        outline: 2px solid #E53E3E;
        background-color: rgba(229, 62, 62, 0.15);
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# 2. CONSTANTES & UTILITAIRES DE SÉCURITÉ
# ==========================================
DATA_FILE = "data/banque_data.json"
os.makedirs("data", exist_ok=True)

DELAI_VERROUILLAGE_DEFAUT = 5  # minutes d'inactivité avant verrouillage

DEFAULT_CATEGORIES = ["Salaire", "Aide", "Virement", "Abonnement", "Voiture", "Cigarettes", "Occasion", "Appartement", "Course"]

DEFAULT_CATEGORY_COLORS = {
    "Salaire": "#22C55E",
    "Aide": "#10B981",
    "Virement": "#3B82F6",
    "Abonnement": "#6366F1",
    "Voiture": "#8B5CF6",
    "Cigarettes": "#EC4899",
    "Occasion": "#F59E0B",
    "Appartement": "#EF4444",
    "Course": "#14B8A6",
    "Virement interne": "#6B7280"
}

def hacher_mot_de_passe(password: str) -> str:
    """
    [OPTIMISATION SÉCURITÉ] Hache le mot de passe en SHA-256.
    Ne stocke et ne compare jamais les mots de passe en texte brut.
    """
    if not password:
        return ""
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

def est_un_hash(valeur: str) -> bool:
    """Indique si la valeur stockée est déjà un hash SHA-256 (et non un ancien mot de passe en clair)."""
    return re.fullmatch(r"[0-9a-f]{64}", valeur) is not None

def lire_delai_verrouillage(valeur) -> int:
    """Valide le délai lu dans le JSON ; revient au délai par défaut s'il est absent ou invalide."""
    if isinstance(valeur, int) and not isinstance(valeur, bool) and 1 <= valeur <= 120:
        return valeur
    return DELAI_VERROUILLAGE_DEFAUT

# ==========================================
# 3. FONCTIONS DE PERSISTANCE DES DONNÉES
# ==========================================
def charger_donnees():
    """
    Charge les données depuis le fichier JSON.
    Assure la rétrocompatibilité avec les anciens mots de passe en clair.
    """
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            comptes = data.get("comptes", ['Compte Courant', 'Livret A', 'Livret B'])
            soldes_initiaux = data.get("soldes_initiaux", {'Compte Courant': 0.0, 'Livret A': 0.0, 'Livret B': 0.0})
            categories = data.get("categories", DEFAULT_CATEGORIES.copy())
            password_enabled = data.get("password_enabled", False)
            app_password = data.get("app_password", "")
            delai_verrouillage = lire_delai_verrouillage(data.get("delai_verrouillage"))
            depenses_habituelles = data.get("depenses_habituelles", [])
            
            category_colors = data.get("category_colors", {})
            for cat in categories + ["Virement interne"]:
                if cat not in category_colors:
                    category_colors[cat] = DEFAULT_CATEGORY_COLORS.get(cat, "#3B82F6")

            trans_list = data.get("transactions", [])
            if trans_list:
                df = pd.DataFrame(trans_list)
                df['Date'] = pd.to_datetime(df['Date']).dt.date
            else:
                df = pd.DataFrame(columns=['ID', 'Date', 'Jour', 'Mois', 'Année', 'Type', 'Compte', 'Compte Cible', 'Catégorie', 'Nom', 'Montant'])
            
            return comptes, soldes_initiaux, categories, category_colors, df, password_enabled, app_password, delai_verrouillage, depenses_habituelles
        except Exception as e:
            st.error(f"Erreur lors de la lecture des données sauvegardées : {e}")
            
    return (
        ['Compte Courant', 'Livret A', 'Livret B'],
        {'Compte Courant': 0.0, 'Livret A': 0.0, 'Livret B': 0.0},
        DEFAULT_CATEGORIES.copy(),
        DEFAULT_CATEGORY_COLORS.copy(),
        pd.DataFrame(columns=['ID', 'Date', 'Jour', 'Mois', 'Année', 'Type', 'Compte', 'Compte Cible', 'Catégorie', 'Nom', 'Montant']),
        False,
        "",
        DELAI_VERROUILLAGE_DEFAUT,
        []
    )

def sauvegarder_donnees():
    """
    [OPTIMISATION SAUVEGARDE ATOMIQUE] 
    Écrit d'abord dans un fichier temporaire .tmp avant d'écraser le fichier principal.
    Évite toute corruption de données en cas d'interruption ou de crash.
    """
    df_to_save = st.session_state['transactions'].copy()
    if not df_to_save.empty:
        df_to_save['Date'] = df_to_save['Date'].astype(str)
        trans_list = df_to_save.to_dict(orient="records")
    else:
        trans_list = []
        
    data = {
        "comptes": st.session_state['comptes'],
        "soldes_initiaux": st.session_state['soldes_initiaux'],
        "categories": st.session_state['categories'],
        "category_colors": st.session_state['category_colors'],
        "transactions": trans_list,
        "password_enabled": st.session_state['password_enabled'],
        "app_password": st.session_state['app_password'],
        "delai_verrouillage": st.session_state['delai_verrouillage'],
        "depenses_habituelles": st.session_state['depenses_habituelles']
    }
    
    temp_file = f"{DATA_FILE}.tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    
    # Remplacement atomique garanti par le système d'exploitation
    os.replace(temp_file, DATA_FILE)

def ajouter_transaction(date_val, type_trans, compte, compte_cible, categorie, nom, montant):
    """
    Point unique de création d'une transaction (formulaires et dépenses habituelles), avec sauvegarde.
    L'index suit le plus grand index existant : après une suppression, len(df) peut désigner une ligne
    encore présente et l'écraser.
    """
    df_trans = st.session_state['transactions']
    nouvel_index = 0 if df_trans.empty else int(df_trans.index.max()) + 1
    nouvel_id = 1 if df_trans.empty else int(df_trans['ID'].max()) + 1

    df_trans.loc[nouvel_index] = {
        'ID': nouvel_id,
        'Date': date_val,
        'Jour': date_val.day,
        'Mois': date_val.month,
        'Année': date_val.year,
        'Type': type_trans,
        'Compte': compte,
        'Compte Cible': compte_cible,
        'Catégorie': categorie,
        'Nom': nom,
        'Montant': float(montant)
    }
    sauvegarder_donnees()

# ==========================================
# 4. CALCULS VECTORISÉS (PERFORMANCES PANDAS)
# ==========================================
def calculer_soldes_actuels():
    """
    [OPTIMISATION PANDAS / VECTORISATION]
    Remplace iterrows() par l'utilisation de groupby() pour un calcul instantané des soldes.
    """
    soldes = st.session_state['soldes_initiaux'].copy()
    df_trans = st.session_state['transactions']

    if not df_trans.empty:
        entrees = df_trans[df_trans['Type'] == 'Entrée'].groupby('Compte')['Montant'].sum()
        sorties = df_trans[df_trans['Type'] == 'Sortie'].groupby('Compte')['Montant'].sum()
        transferts_sortants = df_trans[df_trans['Type'] == 'Transfert'].groupby('Compte')['Montant'].sum()
        transferts_entrants = df_trans[df_trans['Type'] == 'Transfert'].groupby('Compte Cible')['Montant'].sum()

        for cpt in soldes.keys():
            soldes[cpt] += entrees.get(cpt, 0.0)
            soldes[cpt] -= sorties.get(cpt, 0.0)
            soldes[cpt] -= transferts_sortants.get(cpt, 0.0)
            soldes[cpt] += transferts_entrants.get(cpt, 0.0)

    return soldes

def calculer_evolution_soldes(df_annee):
    """
    [OPTIMISATION PANDAS / VECTORISATION]
    Calcule la courbe d'évolution des soldes sans boucle itterows().
    """
    if df_annee.empty:
        return pd.DataFrame(columns=['Date', 'Compte', 'Solde'])

    comptes = st.session_state['comptes']
    records = []

    # Formatage des deltas de flux par transaction
    for _, row in df_annee.iterrows():
        delta = {cpt: 0.0 for cpt in comptes}
        m = float(row['Montant'])
        t = row['Type']
        c_src = row['Compte']
        c_tgt = row['Compte Cible']

        if t == 'Entrée' and c_src in delta:
            delta[c_src] += m
        elif t == 'Sortie' and c_src in delta:
            delta[c_src] -= m
        elif t == 'Transfert':
            if c_src in delta:
                delta[c_src] -= m
            if c_tgt in delta:
                delta[c_tgt] += m

        records.append({'Date': row['Date'], **delta})

    df_deltas = pd.DataFrame(records)
    df_grouped = df_deltas.groupby('Date')[comptes].sum().reset_index()

    # Application des sommes cumulées (Cumsum) ajoutées aux soldes initiaux
    for cpt in comptes:
        init_val = st.session_state['soldes_initiaux'].get(cpt, 0.0)
        df_grouped[cpt] = init_val + df_grouped[cpt].cumsum()

    # Dépivotage (Melt) pour compatibilité avec Plotly
    df_hist = df_grouped.melt(id_vars=['Date'], value_vars=comptes, var_name='Compte', value_name='Solde')
    return df_hist

# ==========================================
# 5. INITIALISATION DE LA SESSION & AUTH
# ==========================================
if 'initialized' not in st.session_state:
    comptes, soldes_initiaux, categories, category_colors, df, pwd_enabled, pwd, delai_verrouillage, depenses_habituelles = charger_donnees()
    st.session_state['comptes'] = comptes
    st.session_state['soldes_initiaux'] = soldes_initiaux
    st.session_state['categories'] = categories
    st.session_state['category_colors'] = category_colors
    st.session_state['transactions'] = df
    st.session_state['password_enabled'] = pwd_enabled
    st.session_state['app_password'] = pwd
    st.session_state['delai_verrouillage'] = delai_verrouillage
    st.session_state['depenses_habituelles'] = depenses_habituelles
    st.session_state['authenticated'] = False
    st.session_state['initialized'] = True

if 'edit_trans_id' not in st.session_state:
    st.session_state['edit_trans_id'] = None

# Panneau des dépenses habituelles : ouvert ou replié, et formulaire affiché ("nouveau", "modifier", "mois")
if 'panneau_ouvert' not in st.session_state:
    st.session_state['panneau_ouvert'] = False
    st.session_state['panneau_formulaire'] = (None, None)

def verrouiller():
    """Ferme l'accès : le mot de passe sera redemandé à la prochaine exécution."""
    st.session_state['authenticated'] = False
    st.session_state['edit_trans_id'] = None

def session_expiree() -> bool:
    """Vrai si le délai d'inactivité est dépassé (heure système : le temps de veille du PC compte)."""
    ecoule = time.time() - st.session_state['derniere_activite']
    return ecoule >= st.session_state['delai_verrouillage'] * 60

def controler_session():
    """
    Contrôle l'expiration AVANT toute action, puis enregistre l'activité.
    À appeler au début du script et de chaque fragment (un fragment se relance sans le reste du script).
    """
    if not st.session_state['password_enabled']:
        return
    if st.session_state['authenticated'] and session_expiree():
        verrouiller()
    if not st.session_state['authenticated']:
        st.rerun(scope="app")
    st.session_state['derniere_activite'] = time.time()

# Détecte l'activité réelle (souris, clavier, tactile) et la signale à Python. À l'expiration, masque
# aussitôt l'écran et demande le verrouillage. Le contrôle qui fait foi reste controler_session().
surveillance_inactivite = st.components.v2.component(
    "surveillance_inactivite",
    js="""
    export default function (component) {
        const { data, parentElement, setTriggerValue } = component;
        const delai = data.delai * 1000;
        const pas = Math.min(20000, delai / 4);

        // Conservé entre deux rendus, remis à zéro à chaque connexion
        if (!window.__inactivite || window.__inactivite.connexion !== data.connexion) {
            window.__inactivite = { connexion: data.connexion, derniere: Date.now(), signalee: Date.now() };
        }
        const etat = window.__inactivite;
        const arret = new AbortController();
        let masque = null, demande = 0, x = null, y = null;

        const arreter = () => {
            arret.abort();
            clearInterval(minuterie);
            if (masque) masque.remove();
        };
        const verifier = () => {
            if (!parentElement.isConnected) return arreter();
            const maintenant = Date.now();
            if (maintenant - etat.derniere >= delai) {
                if (!masque) {
                    masque = document.createElement('div');
                    masque.textContent = '🔒 Session verrouillée';
                    masque.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:#0E1117;' +
                        'color:#FFFFFF;display:flex;align-items:center;justify-content:center;font:600 1.4rem sans-serif;';
                    document.body.appendChild(masque);
                }
                // Répété tant que l'écran de connexion n'est pas affiché (ex. reconnexion après une veille)
                if (maintenant - demande >= 3000) {
                    demande = maintenant;
                    setTriggerValue('signal', { type: 'verrouiller', connexion: data.connexion });
                }
            } else if (etat.derniere > etat.signalee && maintenant - etat.signalee >= pas) {
                etat.signalee = maintenant;
                setTriggerValue('signal', { type: 'activite', connexion: data.connexion });
            }
        };
        const activite = (e) => {
            if (e.type === 'mousemove' || e.type === 'dragover') {
                // Le navigateur émet aussi ces événements sans mouvement réel
                const immobile = x === null || (e.screenX === x && e.screenY === y);
                x = e.screenX; y = e.screenY;
                if (immobile) return;
            }
            verifier();  // un geste fait après l'expiration ne prolonge pas la session
            if (!masque) etat.derniere = Date.now();
        };

        const options = { capture: true, passive: true, signal: arret.signal };
        ['mousemove', 'dragover', 'pointerdown', 'keydown', 'input', 'wheel', 'touchstart']
            .forEach((nom) => document.addEventListener(nom, activite, options));
        document.addEventListener('visibilitychange', verifier, options);
        window.addEventListener('focus', verifier, options);
        const minuterie = setInterval(verifier, 1000);
        verifier();

        return arreter;
    }
    """,
)

@st.fragment
def surveiller_inactivite():
    """Reçoit les signaux du navigateur sans relancer toute l'application."""
    with st.container(key="zone_surveillance"):
        signal = surveillance_inactivite(
            key="surveillance_inactivite",
            data={
                "delai": st.session_state['delai_verrouillage'] * 60,
                "connexion": st.session_state['connexion_id'],
            },
            on_signal_change=lambda: None,
            height=1,
        ).signal
    # Un signal émis avant la dernière connexion est périmé : il ne doit pas reverrouiller la session
    if not signal or signal['connexion'] != st.session_state['connexion_id']:
        return
    if signal['type'] == "verrouiller":
        verrouiller()
        st.rerun(scope="app")
    controler_session()

if st.session_state['password_enabled'] and st.session_state['authenticated'] and session_expiree():
    verrouiller()

# Écran de vérification du mot de passe
if st.session_state['password_enabled'] and not st.session_state['authenticated']:
    st.title("🔒 Accès Protégé")
    st.info("Cette application est protégée. Veuillez entrer le mot de passe pour accéder à vos comptes.")
    
    col_pwd1, col_pwd2, col_pwd3 = st.columns([1, 2, 1])
    with col_pwd2:
        with st.form("login_form"):
            username_input = st.text_input("Identifiant", value="Admin")
            pwd_input = st.text_input("Mot de passe", type="password")
            submit_login = st.form_submit_button("Déverrouiller l'accès")
            
            if submit_login:
                hash_input = hacher_mot_de_passe(pwd_input)
                stored_pwd = st.session_state['app_password']
                
                # Le mot de passe en clair n'est accepté que si le JSON contient encore un ancien mot de
                # passe non haché : le hash lui-même ne doit jamais servir de mot de passe.
                ancien_en_clair = not est_un_hash(stored_pwd) and pwd_input == stored_pwd
                if hash_input == stored_pwd or ancien_en_clair:
                    if ancien_en_clair:
                        # Migration automatique du mot de passe en clair vers hash SHA-256
                        st.session_state['app_password'] = hash_input
                        sauvegarder_donnees()
                    st.session_state['authenticated'] = True
                    st.session_state['derniere_activite'] = time.time()
                    st.session_state['connexion_id'] = str(time.time())
                    st.rerun()
                else:
                    st.error("Mot de passe incorrect.")
                    
    components.html(
        """
        <script>
        setTimeout(function() {
            const doc = window.parent.document;
            const inputs = doc.querySelectorAll('input');
            inputs.forEach(input => {
                if (input.type === 'password') {
                    input.setAttribute('autocomplete', 'current-password');
                    input.setAttribute('name', 'password');
                } else if (input.type === 'text') {
                    input.setAttribute('autocomplete', 'username');
                    input.setAttribute('name', 'username');
                }
            });
        }, 300);
        </script>
        """,
        height=0,
        width=0,
    )
    st.stop()

if st.session_state['password_enabled']:
    controler_session()
    surveiller_inactivite()

# ==========================================
# 6. ARCHITECTURE MODULAIRE (FONCTIONS PAR ONGLET)
# ==========================================

def afficher_dashboard(df, mois_dict):
    """[OPTIMISATION MODULARITÉ] Logique complète du Dashboard."""
    st.header("Tableau de bord")
    
    col_dash1, col_dash2 = st.columns(2)
    annees_dispos = list(range(2020, datetime.datetime.now().year + 5))
    
    with col_dash1:
        annee_dash = st.selectbox(
            "Année du Dashboard", 
            annees_dispos, 
            index=annees_dispos.index(datetime.datetime.now().year),
            key="dash_annee"
        )
    with col_dash2:
        mois_dash = st.selectbox(
            "Mois à analyser", 
            list(mois_dict.keys()), 
            format_func=lambda x: mois_dict[x], 
            index=datetime.datetime.now().month - 1,
            key="dash_mois"
        )

    soldes_actuels = calculer_soldes_actuels()
    total_general = sum(soldes_actuels.values())
    
    cols = st.columns(len(soldes_actuels) + 1 if len(soldes_actuels) > 0 else 1)
    
    color_tot = "#22C55E" if total_general >= 0 else "#EF4444"
    cols[0].markdown(f"""
    <div style="background-color: #FFFFFF; border: 1px solid #E5E7EB; border-left: 5px solid {color_tot}; border-radius: 6px; padding: 6px 12px; box-shadow: 0 1px 2px rgba(0,0,0,0.05);">
        <div style="color: #000000; font-weight: 600; font-size: 0.82rem;">🌐 TOTAL GÉNÉRAL</div>
        <div style="color: {color_tot}; font-size: 1.25rem; font-weight: bold;">{total_general:.2f} €</div>
    </div>
    """, unsafe_allow_html=True)
    
    for i, (compte, solde) in enumerate(soldes_actuels.items(), start=1):
        color_cpt = "#22C55E" if solde >= 0 else "#EF4444"
        cols[i].markdown(f"""
        <div style="background-color: #FFFFFF; border: 1px solid #E5E7EB; border-left: 5px solid {color_cpt}; border-radius: 6px; padding: 6px 12px; box-shadow: 0 1px 2px rgba(0,0,0,0.05);">
            <div style="color: #000000; font-weight: 600; font-size: 0.82rem;">{compte}</div>
            <div style="color: {color_cpt}; font-size: 1.25rem; font-weight: bold;">{solde:.2f} €</div>
        </div>
        """, unsafe_allow_html=True)

    st.divider()

    if df.empty:
        st.info("Aucune transaction enregistrée. Rendez-vous dans l'onglet 'Transactions' pour commencer.")
    else:
        df_in_out = df[df['Type'].isin(['Entrée', 'Sortie'])]
        df_sorties = df[df['Type'] == 'Sortie']

        col_mois, col_annee = st.columns(2)

        # --- BLOC MOIS ---
        with col_mois:
            st.subheader(f"📅 Analyse Mensuelle ({mois_dict[mois_dash]} {annee_dash})")
            
            df_in_out_mois = df_in_out[(df_in_out['Année'] == annee_dash) & (df_in_out['Mois'] == mois_dash)]
            balance_mois = df_in_out_mois.groupby('Type')['Montant'].sum()
            entrees_mois = balance_mois.get('Entrée', 0.0)
            sorties_mois = balance_mois.get('Sortie', 0.0)
            bal_mois_val = entrees_mois - sorties_mois
            color_mois = "#22C55E" if bal_mois_val >= 0 else "#EF4444"

            st.markdown(f"""
            <div style="background-color: #FFFFFF; border: 1px solid #E5E7EB; border-left: 4px solid {color_mois}; border-radius: 6px; padding: 8px 12px; box-shadow: 0 1px 2px rgba(0,0,0,0.05); margin-bottom: 6px;">
                <div style="color: #4B5563; font-weight: 600; font-size: 13px;">Balance de {mois_dict[mois_dash]} {annee_dash}</div>
                <div style="color: {color_mois}; font-size: 22px; font-weight: bold; margin: 2px 0;">{bal_mois_val:.2f} €</div>
                <div style="color: #6B7280; font-size: 12px;">➕ {entrees_mois:.2f} € | ➖ {sorties_mois:.2f} €</div>
            </div>
            """, unsafe_allow_html=True)

            st.markdown("**Dépenses du mois**")
            df_mois_depenses = df_sorties[(df_sorties['Année'] == annee_dash) & (df_sorties['Mois'] == mois_dash)]
            if not df_mois_depenses.empty:
                fig_pie_mois = px.pie(
                    df_mois_depenses, 
                    values='Montant', 
                    names='Catégorie', 
                    color='Catégorie',
                    color_discrete_map=st.session_state['category_colors'],
                    hole=0.4
                )
                fig_pie_mois.update_traces(textinfo='percent+value')
                fig_pie_mois.update_layout(
                    height=280, 
                    margin=dict(l=0, r=0, t=10, b=10), 
                    legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.0)
                )
                st.plotly_chart(fig_pie_mois, use_container_width=True, key="graph_depenses_mois")
            else:
                st.info(f"Aucune dépense en {mois_dict[mois_dash]} {annee_dash}.")

            st.markdown("**Entrées du mois**")
            df_mois_entrees = df[(df['Type'] == 'Entrée') & (df['Année'] == annee_dash) & (df['Mois'] == mois_dash)]
            if not df_mois_entrees.empty:
                fig_pie_mois_ent = px.pie(
                    df_mois_entrees, 
                    values='Montant', 
                    names='Catégorie', 
                    color='Catégorie',
                    color_discrete_map=st.session_state['category_colors'],
                    hole=0.4
                )
                fig_pie_mois_ent.update_traces(textinfo='percent+value')
                fig_pie_mois_ent.update_layout(
                    height=280, 
                    margin=dict(l=0, r=0, t=10, b=10), 
                    legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.0)
                )
                st.plotly_chart(fig_pie_mois_ent, use_container_width=True, key="graph_entrees_mois")
            else:
                st.info(f"Aucune entrée en {mois_dict[mois_dash]} {annee_dash}.")

        # --- BLOC ANNÉE ---
        with col_annee:
            st.subheader(f"🗓️ Analyse Annuelle ({annee_dash})")
            
            balance_annee = df_in_out[df_in_out['Année'] == annee_dash].groupby('Type')['Montant'].sum()
            entrees_annee = balance_annee.get('Entrée', 0.0)
            sorties_annee = balance_annee.get('Sortie', 0.0)
            bal_annee_val = entrees_annee - sorties_annee
            color_annee = "#22C55E" if bal_annee_val >= 0 else "#EF4444"

            st.markdown(f"""
            <div style="background-color: #FFFFFF; border: 1px solid #E5E7EB; border-left: 4px solid {color_annee}; border-radius: 6px; padding: 8px 12px; box-shadow: 0 1px 2px rgba(0,0,0,0.05); margin-bottom: 6px;">
                <div style="color: #4B5563; font-weight: 600; font-size: 13px;">Balance Annuelle ({annee_dash})</div>
                <div style="color: {color_annee}; font-size: 22px; font-weight: bold; margin: 2px 0;">{bal_annee_val:.2f} €</div>
                <div style="color: #6B7280; font-size: 12px;">➕ {entrees_annee:.2f} € | ➖ {sorties_annee:.2f} €</div>
            </div>
            """, unsafe_allow_html=True)

            st.markdown("**Dépenses de l'année**")
            df_an_depenses = df_sorties[df_sorties['Année'] == annee_dash]
            if not df_an_depenses.empty:
                fig_pie_an = px.pie(
                    df_an_depenses, 
                    values='Montant', 
                    names='Catégorie', 
                    color='Catégorie',
                    color_discrete_map=st.session_state['category_colors'],
                    hole=0.4
                )
                fig_pie_an.update_traces(textinfo='percent+value')
                fig_pie_an.update_layout(
                    height=280, 
                    margin=dict(l=0, r=0, t=10, b=10), 
                    legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.0)
                )
                st.plotly_chart(fig_pie_an, use_container_width=True, key="graph_depenses_annee")
            else:
                st.info(f"Aucune dépense en {annee_dash}.")

            st.markdown("**Entrées de l'année**")
            df_an_entrees = df[(df['Type'] == 'Entrée') & (df['Année'] == annee_dash)]
            if not df_an_entrees.empty:
                fig_pie_an_ent = px.pie(
                    df_an_entrees, 
                    values='Montant', 
                    names='Catégorie', 
                    color='Catégorie',
                    color_discrete_map=st.session_state['category_colors'],
                    hole=0.4
                )
                fig_pie_an_ent.update_traces(textinfo='percent+value')
                fig_pie_an_ent.update_layout(
                    height=280, 
                    margin=dict(l=0, r=0, t=10, b=10), 
                    legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.0)
                )
                st.plotly_chart(fig_pie_an_ent, use_container_width=True, key="graph_entrees_annee")
            else:
                st.info(f"Aucune entrée en {annee_dash}.")

        st.divider()

        # ÉVOLUTION DES SOLDES (Version Optimisée)
        st.subheader(f"📈 Évolution des soldes en {annee_dash}")
        df_annee = df[df['Année'] == annee_dash].sort_values(by=['Mois', 'Jour'])
        
        if not df_annee.empty:
            df_hist = calculer_evolution_soldes(df_annee)
            
            account_colors = {}
            for cpt in st.session_state['comptes']:
                cpt_lower = cpt.lower()
                if 'livret a' in cpt_lower:
                    account_colors[cpt] = "#3B82F6"
                elif 'courant' in cpt_lower or 'compte' in cpt_lower:
                    account_colors[cpt] = "#EF4444"
                elif 'livret' in cpt_lower:
                    account_colors[cpt] = "#F59E0B"
                else:
                    account_colors[cpt] = "#10B981"
            
            fig_evo = px.line(
                df_hist, 
                x='Date', 
                y='Solde', 
                color='Compte', 
                markers=True,
                color_discrete_map=account_colors
            )
            fig_evo.update_layout(height=270, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_evo, use_container_width=True)
        else:
            st.write(f"Aucune donnée disponible pour l'année {annee_dash}.")

        st.divider()

        # Moyennes Mensuelles & Totaux
        col_moyenne_dep, col_moyenne_ent = st.columns(2)
        
        with col_moyenne_dep:
            st.subheader(f"🔻 Moyenne des dépenses ({annee_dash})")
            df_sorties_annee = df_sorties[df_sorties['Année'] == annee_dash]
            
            if not df_sorties_annee.empty:
                nb_mois_actifs = df_sorties_annee['Mois'].nunique()
                
                df_total_dep = df_sorties_annee.groupby('Catégorie')['Montant'].sum().reset_index()
                df_total_dep.columns = ['Catégorie', 'Total Annuel (€)']
                
                df_moyenne_dep = df_total_dep.copy()
                df_moyenne_dep['Moyenne (€/mois)'] = df_moyenne_dep['Total Annuel (€)'] / nb_mois_actifs
                
                st.markdown("**Moyenne mensuelle**")
                fig_bar_dep = px.bar(df_moyenne_dep, y='Catégorie', x='Moyenne (€/mois)', color='Moyenne (€/mois)',
                                     orientation='h', color_continuous_scale='Reds', text_auto='.2f')
                fig_bar_dep.update_layout(height=280, margin=dict(l=10, r=10, t=20, b=10), yaxis={'categoryorder':'total ascending'})
                st.plotly_chart(fig_bar_dep, use_container_width=True)
            else:
                st.write(f"Aucune dépense enregistrée en {annee_dash}.")

        with col_moyenne_ent:
            st.subheader(f"🍏 Moyenne des entrées ({annee_dash})")
            df_entrees_annee = df[(df['Type'] == 'Entrée') & (df['Année'] == annee_dash)]
            
            if not df_entrees_annee.empty:
                nb_mois_actifs_in = df_entrees_annee['Mois'].nunique()
                
                df_total_ent = df_entrees_annee.groupby('Catégorie')['Montant'].sum().reset_index()
                df_total_ent.columns = ['Catégorie', 'Total Annuel (€)']
                
                df_moyenne_ent = df_total_ent.copy()
                df_moyenne_ent['Moyenne (€/mois)'] = df_moyenne_ent['Total Annuel (€)'] / nb_mois_actifs_in
                
                st.markdown("**Moyenne mensuelle**")
                fig_bar_ent = px.bar(df_moyenne_ent, y='Catégorie', x='Moyenne (€/mois)', color='Moyenne (€/mois)',
                                     orientation='h', color_continuous_scale='Greens', text_auto='.2f')
                fig_bar_ent.update_layout(height=280, margin=dict(l=10, r=10, t=20, b=10), yaxis={'categoryorder':'total ascending'})
                st.plotly_chart(fig_bar_ent, use_container_width=True)
            else:
                st.write(f"Aucune entrée d'argent enregistrée en {annee_dash}.")


# Cartes à glisser. Le composant est rendu dans la page (sans iframe), ce qui permet de déposer une carte
# sur les conteneurs "zone_mois_<année>_<mois>_..." de la liste des transactions.
cartes_habituelles = st.components.v2.component(
    "cartes_habituelles",
    html="<div class='cartes'></div>",
    css="""
    .cartes { display: flex; flex-direction: column; gap: 6px; font-family: var(--st-font); }
    .carte {
        display: flex; align-items: center; gap: 6px; padding: 6px 8px; cursor: grab;
        background: #FFFFFF; color: #1E293B; border: 1px solid #E5E7EB; border-left: 4px solid;
        border-radius: 6px; box-shadow: 0 1px 2px rgba(0,0,0,0.05);
    }
    .carte:active { cursor: grabbing; }
    .texte { flex: 1; min-width: 0; }
    .nom { font-weight: 600; font-size: 0.85rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .detail { color: #64748B; font-size: 0.72rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .montant { color: #EF4444; font-weight: bold; font-size: 0.85rem; white-space: nowrap; }
    button { background: none; border: none; cursor: pointer; padding: 2px; font-size: 0.85rem; border-radius: 4px; }
    button:hover, button:focus-visible { background: #E2E8F0; }
    """,
    js="""
    export default function (component) {
        const { data, parentElement, setTriggerValue } = component;
        const racine = parentElement.querySelector('.cartes');
        const arret = new AbortController();
        let enCours = null, zone = null;

        const identifiant = () => Date.now() + '-' + Math.random();
        const survoler = (nouvelle) => {
            if (nouvelle === zone) return;
            zone?.removeAttribute('data-survol');
            zone = nouvelle;
            zone?.setAttribute('data-survol', '');
        };
        const terminer = () => {
            survoler(null);
            enCours = null;
            document.body.removeAttribute('data-glisser');
        };
        const zoneSous = (e) => {
            const cible = e.target instanceof Element ? e.target : e.target.parentElement;
            return cible?.closest('[class*="st-key-zone_mois_"]') ?? null;
        };
        const element = (balise, classe, texte) => {
            const el = document.createElement(balise);
            el.className = classe;
            el.textContent = texte;
            return el;
        };

        racine.replaceChildren(...data.map((d) => {
            const carte = element('div', 'carte', '');
            carte.draggable = true;
            carte.style.borderLeftColor = d.couleur;
            carte.title = 'Glisser vers un mois';
            const texte = element('div', 'texte', '');
            texte.append(element('div', 'nom', d.nom), element('div', 'detail', d.detail));
            carte.append(texte, element('div', 'montant', d.montant));
            [['mois', '➕', 'Ajouter au mois…'], ['modifier', '✏️', 'Modifier'], ['supprimer', '🗑️', 'Supprimer']]
                .forEach(([type, icone, aide]) => {
                    const bouton = element('button', '', icone);
                    bouton.title = aide;
                    bouton.setAttribute('aria-label', aide + ' : ' + d.nom);
                    bouton.onclick = () => setTriggerValue('action', { uid: identifiant(), type, id: d.id });
                    carte.append(bouton);
                });
            carte.ondragstart = (e) => {
                enCours = d.id;
                e.dataTransfer.effectAllowed = 'copy';
                e.dataTransfer.setData('text/plain', d.nom);
                document.body.setAttribute('data-glisser', '');
            };
            carte.ondragend = terminer;
            return carte;
        }));

        ['dragenter', 'dragover'].forEach((nom) => document.addEventListener(nom, (e) => {
            if (enCours === null) return;
            survoler(zoneSous(e));
            if (zone) {
                e.preventDefault();
                e.dataTransfer.dropEffect = 'copy';
            }
        }, { signal: arret.signal }));
        document.addEventListener('drop', (e) => {
            if (enCours === null) return;
            e.preventDefault();
            const mois = zoneSous(e)?.className.match(/st-key-zone_mois_(\\d+)_(\\d+)_/);
            if (mois) {
                setTriggerValue('depot', {
                    uid: identifiant(),
                    id: enCours, annee: Number(mois[1]), mois: Number(mois[2]),
                });
            }
            terminer();
        }, { signal: arret.signal });

        return () => { arret.abort(); terminer(); };
    }
    """,
)

def ajouter_habituelle_au_mois(depense, annee, mois, mois_dict):
    """Crée la transaction du mois à partir d'une dépense habituelle, puis relance l'application."""
    libelle = f"« {depense['Nom']} »"
    periode = f"{mois_dict[mois]} {annee}"

    if depense['Compte'] not in st.session_state['comptes']:
        st.session_state['notification'] = (f"{libelle} non ajoutée : le compte « {depense['Compte']} » n'existe plus. Modifiez la dépense habituelle.", "❌")
        st.rerun()

    df_trans = st.session_state['transactions']
    deja_presente = (
        (df_trans['Type'] == 'Sortie') & (df_trans['Année'] == annee) & (df_trans['Mois'] == mois)
        & (df_trans['Nom'].astype(str).str.strip().str.casefold() == depense['Nom'].casefold())
    ).any()

    # Jour inexistant dans le mois (ex : 31 février) : dernier jour du mois
    jour = min(depense['Jour'], calendar.monthrange(annee, mois)[1])
    ajouter_transaction(datetime.date(annee, mois, jour), "Sortie", depense['Compte'], None, depense['Catégorie'], depense['Nom'], depense['Montant'])

    if deja_presente:
        st.session_state['notification'] = (f"{libelle} existait déjà en {periode} : elle y figure maintenant une fois de plus.", "⚠️")
    else:
        st.session_state['notification'] = (f"{libelle} ajoutée au {jour:02d}/{mois:02d}/{annee}.", "✅")
    st.rerun()

def ouvrir_formulaire_habituelle(mode, id_depense=None):
    st.session_state['panneau_formulaire'] = (mode, id_depense)

def basculer_panneau():
    st.session_state['panneau_ouvert'] = not st.session_state['panneau_ouvert']
    ouvrir_formulaire_habituelle(None)

@st.fragment
def afficher_panneau_habituelles(mois_dict, annees_dispos):
    """Panneau rétractable, fixé au bord droit de l'onglet Transactions."""
    controler_session()
    ouvert = st.session_state['panneau_ouvert']
    fond = "#F8FAFC" if st.context.theme.type == "light" else "#1A1C24"
    
    with st.container(key="panneau_habituelles"):
        st.markdown(f"""
        <style>
            .st-key-panneau_habituelles {{
                position: fixed; top: 8.5rem; right: 8px; z-index: 100;
                width: {'330px' if ouvert else 'max-content'};
                max-height: calc(100vh - 9.5rem); overflow-y: auto;
                padding: {'10px 14px' if ouvert else '0'};
                background-color: {fond}; border: 1px solid #E53E3E; border-right: none;
                border-radius: 8px 0 0 8px; box-shadow: -2px 2px 8px rgba(0,0,0,0.25);
            }}
            .st-key-panneau_habituelles > div:has(style) {{ display: none; }}
            {'[role="tabpanel"]:has(.st-key-panneau_habituelles) { padding-right: 270px; }' if ouvert else ''}
        </style>
        """, unsafe_allow_html=True)

        st.button(
            "🔁 Dépenses habituelles ▶" if ouvert else "◀ 🔁",
            key="bascule_panneau",
            help="Replier le panneau" if ouvert else "Afficher les dépenses habituelles",
            on_click=basculer_panneau,
            width="stretch"
        )
        if not ouvert:
            return

        depenses = st.session_state['depenses_habituelles']
        if depenses:
            st.caption("Glissez une dépense sur un mois de la liste, ou utilisez ➕.")
            resultat = cartes_habituelles(
                key="cartes_habituelles",
                data=[{
                    "id": d['ID'],
                    "nom": d['Nom'],
                    "detail": f"Le {d['Jour']} · {d['Catégorie']} · {d['Compte']}",
                    "montant": f"{d['Montant']:.2f} €",
                    "couleur": st.session_state['category_colors'].get(d['Catégorie'], "#3B82F6"),
                } for d in depenses],
                on_action_change=lambda: None,
                on_depot_change=lambda: None,
            )

            # L'identifiant unique de chaque geste évite de le traiter deux fois si Streamlit relance le script
            depot = resultat.depot
            if depot and depot['uid'] != st.session_state.get('dernier_depot'):
                st.session_state['dernier_depot'] = depot['uid']
                depense = next((d for d in depenses if d['ID'] == depot['id']), None)
                if depense:
                    ajouter_habituelle_au_mois(depense, depot['annee'], depot['mois'], mois_dict)

            action = resultat.action
            if action and action['uid'] == st.session_state.get('derniere_action'):
                action = None
            if action:
                st.session_state['derniere_action'] = action['uid']
            if action and action['type'] == "supprimer":
                st.session_state['depenses_habituelles'] = [d for d in depenses if d['ID'] != action['id']]
                ouvrir_formulaire_habituelle(None)
                sauvegarder_donnees()
                st.session_state['notification'] = ("Dépense habituelle supprimée !", "🗑️")
                st.rerun()
            elif action:
                ouvrir_formulaire_habituelle(action['type'], action['id'])
        else:
            st.caption("Enregistrez ici vos dépenses mensuelles, puis glissez-les sur un mois de la liste.")

        mode, id_depense = st.session_state['panneau_formulaire']
        depense = next((d for d in depenses if d['ID'] == id_depense), None)

        if mode == "mois" and depense:
            aujourd_hui = datetime.date.today()
            with st.form(f"form_hab_mois_{id_depense}"):
                st.markdown(f"**Ajouter « {depense['Nom']} » au mois…**")
                mois = st.selectbox("Mois", list(mois_dict.keys()), format_func=lambda x: mois_dict[x], index=aujourd_hui.month - 1)
                annee = st.selectbox("Année", annees_dispos, index=annees_dispos.index(aujourd_hui.year))
                if st.form_submit_button("➕ Ajouter", width="stretch"):
                    ouvrir_formulaire_habituelle(None)
                    ajouter_habituelle_au_mois(depense, annee, mois, mois_dict)
                st.form_submit_button("❌ Annuler", on_click=ouvrir_formulaire_habituelle, args=(None,), width="stretch")

        elif mode == "nouveau" or (mode == "modifier" and depense):
            comptes = st.session_state['comptes']
            categories = st.session_state['categories']
            valeurs = depense or {}
            with st.form(f"form_hab_{mode}_{id_depense}"):
                st.markdown("**Modifier la dépense habituelle**" if depense else "**Nouvelle dépense habituelle**")
                nom = st.text_input("Nom", value=valeurs.get('Nom', ""))
                montant = st.number_input("Montant (€)", min_value=0.01, step=1.0, value=valeurs.get('Montant', 0.01))
                categorie = st.selectbox("Catégorie", categories, index=categories.index(valeurs['Catégorie']) if valeurs.get('Catégorie') in categories else 0)
                compte = st.selectbox("Compte", comptes, index=comptes.index(valeurs['Compte']) if valeurs.get('Compte') in comptes else 0)
                jour = st.number_input("Jour du mois", min_value=1, max_value=31, value=valeurs.get('Jour', 1))
                
                if st.form_submit_button("💾 Enregistrer", width="stretch"):
                    if not nom.strip():
                        st.error("Le nom est obligatoire.")
                    else:
                        nouvelle = {
                            'ID': depense['ID'] if depense else max((d['ID'] for d in depenses), default=0) + 1,
                            'Nom': nom.strip(),
                            'Montant': float(montant),
                            'Catégorie': categorie,
                            'Compte': compte,
                            'Jour': int(jour)
                        }
                        if depense:
                            st.session_state['depenses_habituelles'] = [nouvelle if d['ID'] == id_depense else d for d in depenses]
                        else:
                            st.session_state['depenses_habituelles'] = depenses + [nouvelle]
                        ouvrir_formulaire_habituelle(None)
                        sauvegarder_donnees()
                        st.session_state['notification'] = ("Dépense habituelle enregistrée !", "✅")
                        st.rerun()
                st.form_submit_button("❌ Annuler", on_click=ouvrir_formulaire_habituelle, args=(None,), width="stretch")
        else:
            st.button("➕ Nouvelle dépense habituelle", on_click=ouvrir_formulaire_habituelle, args=("nouveau",), width="stretch")


def afficher_transactions(df, mois_dict):
    """[OPTIMISATION MODULARITÉ] Logique de gestion des Transactions."""
    st.markdown("<h2 style='margin-top: -15px; margin-bottom: 8px;'>📝 Mes Transactions</h2>", unsafe_allow_html=True)
    
    soldes_actuels_t2 = calculer_soldes_actuels()
    total_general_t2 = sum(soldes_actuels_t2.values())
    
    cols_t2 = st.columns(len(soldes_actuels_t2) + 1 if len(soldes_actuels_t2) > 0 else 1)
    
    color_tot_t2 = "#22C55E" if total_general_t2 >= 0 else "#EF4444"
    cols_t2[0].markdown(f"""
    <div style="background-color: #FFFFFF; border: 1px solid #E5E7EB; border-left: 4px solid {color_tot_t2}; border-radius: 6px; padding: 4px 10px; box-shadow: 0 1px 2px rgba(0,0,0,0.05);">
        <div style="color: #000000; font-weight: 600; font-size: 0.75rem;">🌐 TOTAL GÉNÉRAL</div>
        <div style="color: {color_tot_t2}; font-size: 1.1rem; font-weight: bold;">{total_general_t2:.2f} €</div>
    </div>
    """, unsafe_allow_html=True)
    
    for i, (compte, solde) in enumerate(soldes_actuels_t2.items(), start=1):
        color_cpt = "#22C55E" if solde >= 0 else "#EF4444"
        cols_t2[i].markdown(f"""
        <div style="background-color: #FFFFFF; border: 1px solid #E5E7EB; border-left: 4px solid {color_cpt}; border-radius: 6px; padding: 4px 10px; box-shadow: 0 1px 2px rgba(0,0,0,0.05);">
            <div style="color: #000000; font-weight: 600; font-size: 0.75rem;">{compte}</div>
            <div style="color: {color_cpt}; font-size: 1.1rem; font-weight: bold;">{solde:.2f} €</div>
        </div>
        """, unsafe_allow_html=True)
    
    st.markdown("<div style='margin-bottom: 8px;'></div>", unsafe_allow_html=True)

    annees_dispos = list(range(2020, datetime.datetime.now().year + 5))
    
    with st.expander("➕ Enregistrer une Entrée ou Sortie d'argent", expanded=False):
        with st.form("ajout_transaction_form", clear_on_submit=True):
            col1, col2 = st.columns(2)
            
            with col1:
                type_trans = st.radio("Type de transaction", ["Entrée", "Sortie"], index=1)
                annee_saisie = st.selectbox("Année de la transaction", annees_dispos, index=annees_dispos.index(datetime.datetime.now().year))
                mois_choisi_num = st.selectbox("Mois", list(mois_dict.keys()), format_func=lambda x: mois_dict[x], index=datetime.datetime.now().month - 1)
                jour = st.number_input("Jour du mois", min_value=1, max_value=31, value=datetime.datetime.now().day)
                
            with col2:
                compte = st.selectbox("Compte", st.session_state['comptes'])
                categorie = st.selectbox("Catégorie", st.session_state['categories'])
                nom = st.text_input("Nom / Description")
                montant = st.number_input("Montant (€)", min_value=0.01, step=1.0)
            
            submit_btn = st.form_submit_button("💾 Enregistrer la transaction")
            
            if submit_btn:
                try:
                    date_val = datetime.date(annee_saisie, mois_choisi_num, int(jour))
                    ajouter_transaction(date_val, type_trans, compte, None, categorie, nom, montant)
                    st.success("Transaction enregistrée et sauvegardée !")
                    st.rerun()
                except ValueError:
                    st.error("Date invalide (ex: 31 Février).")

    with st.expander("🔄 Enregistrer un Transfert entre comptes", expanded=False):
        with st.form("ajout_transfert_form", clear_on_submit=True):
            st.markdown("**(Mouvement d'argent entre deux de vos comptes internes)**")
            col1, col2 = st.columns(2)
            
            with col1:
                st.write("**Type :** Transfert")
                annee_saisie_t = st.selectbox("Année de la transaction", annees_dispos, index=annees_dispos.index(datetime.datetime.now().year), key="annee_t")
                mois_choisi_num_t = st.selectbox("Mois ", list(mois_dict.keys()), format_func=lambda x: mois_dict[x], index=datetime.datetime.now().month - 1, key="mois_t")
                jour_t = st.number_input("Jour du mois ", min_value=1, max_value=31, value=datetime.datetime.now().day, key="jour_t")
                
            with col2:
                compte_source = st.selectbox("Compte de DÉPART", st.session_state['comptes'], key="compte_depart")
                compte_cible = st.selectbox("Compte d'ARRIVÉE", st.session_state['comptes'], key="compte_arrivee")
                
                nom_t = st.text_input("Nom / Description ", value="Virement interne", key="nom_t")
                montant_t = st.number_input("Montant à transférer (€)", min_value=0.01, step=1.0, key="mont_t")
            
            submit_btn_t = st.form_submit_button("🔄 Effectuer le transfert")
            
            if submit_btn_t:
                if compte_source == compte_cible:
                    st.error("Le compte de départ et d'arrivée ne peuvent pas être les mêmes.")
                else:
                    try:
                        date_val_t = datetime.date(annee_saisie_t, mois_choisi_num_t, int(jour_t))
                        ajouter_transaction(date_val_t, "Transfert", compte_source, compte_cible, "Virement interne", nom_t, montant_t)
                        st.success("Transfert enregistré et sauvegardé !")
                        st.rerun()
                    except ValueError:
                        st.error("Date invalide.")

    st.divider()

    st.markdown("### 🔍 Recherche & Filtres")
    f_col1, f_col2, f_col3, f_col4, f_col5, f_col6 = st.columns([1.2, 1.8, 1.5, 1.5, 1.2, 2.0])
    
    with f_col1:
        annee_filtre = st.selectbox("Année", ["Toutes"] + annees_dispos, index=annees_dispos.index(datetime.datetime.now().year) + 1, key="f_annee")
        
    with f_col2:
        search_query = st.text_input("Recherche (Nom)", "", placeholder="Ex: Course, Netflix...", key="f_query")
        
    with f_col3:
        cat_filtre = st.selectbox("Catégorie", ["Toutes"] + st.session_state['categories'] + ["Virement interne"], key="f_cat")
        
    with f_col4:
        compte_filtre = st.selectbox("Compte", ["Tous"] + st.session_state['comptes'], key="f_compte")
        
    with f_col5:
        type_filtre = st.selectbox("Type", ["Tous", "Entrée", "Sortie", "Transfert"], key="f_type")
        
    with f_col6:
        tri_filtre = st.selectbox(
            "Tri d'affichage",
            ["Date (Décroissant)", "Date (Croissant)", "Montant (Croissant)", "Montant (Décroissant)", "Par Catégorie"],
            key="f_tri"
        )

    df_filtered = st.session_state['transactions'].copy()

    if annee_filtre != "Toutes":
        df_filtered = df_filtered[df_filtered['Année'] == int(annee_filtre)]

    if search_query.strip():
        df_filtered = df_filtered[df_filtered['Nom'].str.contains(search_query.strip(), case=False, na=False)]

    if cat_filtre != "Toutes":
        df_filtered = df_filtered[df_filtered['Catégorie'] == cat_filtre]

    if compte_filtre != "Tous":
        df_filtered = df_filtered[(df_filtered['Compte'] == compte_filtre) | (df_filtered['Compte Cible'] == compte_filtre)]

    if type_filtre != "Tous":
        df_filtered = df_filtered[df_filtered['Type'] == type_filtre]

    if tri_filtre == "Date (Décroissant)":
        df_filtered = df_filtered.sort_values(by=['Année', 'Mois', 'Jour', 'ID'], ascending=[False, False, False, False])
    elif tri_filtre == "Date (Croissant)":
        df_filtered = df_filtered.sort_values(by=['Année', 'Mois', 'Jour', 'ID'], ascending=[True, True, True, True])
    elif tri_filtre == "Montant (Croissant)":
        df_filtered = df_filtered.sort_values(by=['Montant', 'ID'], ascending=[True, True])
    elif tri_filtre == "Montant (Décroissant)":
        df_filtered = df_filtered.sort_values(by=['Montant', 'ID'], ascending=[False, False])
    elif tri_filtre == "Par Catégorie":
        df_filtered = df_filtered.sort_values(by=['Catégorie', 'Montant'], ascending=[True, False])

    tot_entrees = df_filtered[df_filtered['Type'] == 'Entrée']['Montant'].sum()
    tot_sorties = df_filtered[df_filtered['Type'] == 'Sortie']['Montant'].sum()
    diff_net = tot_entrees - tot_sorties
    color_net = "#22C55E" if diff_net >= 0 else "#EF4444"

    st.markdown(f"""
    <div style="background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 8px 14px; margin-top: 6px; margin-bottom: 12px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;">
        <div>
            <span style="font-weight: bold; color: #1E293B;">📊 Résumé de la sélection :</span> &nbsp;
            <span style="color: #22C55E; font-weight: 600;">➕ Entrées : {tot_entrees:.2f} €</span> &nbsp;|&nbsp;
            <span style="color: #EF4444; font-weight: 600;">➖ Dépenses : {tot_sorties:.2f} €</span> &nbsp;|&nbsp;
            <span style="color: {color_net}; font-weight: bold;">⚖️ Net : {diff_net:+.2f} €</span>
        </div>
        <div style="color: #64748B; font-size: 0.85rem; font-weight: 500;">
            <b>{len(df_filtered)}</b> transaction(s) trouvée(s)
        </div>
    </div>
    """, unsafe_allow_html=True)

    def titre_mois(annee, mois):
        st.markdown(f"<h3 style='margin-top: 20px; margin-bottom: 6px; color: #E53E3E; border-bottom: 1px solid #E53E3E; padding-bottom: 2px;'>📅 {mois_dict[mois]} {annee}</h3>", unsafe_allow_html=True)

    # Le mois suivant et le mois en cours restent disponibles pour un dépôt même sans transaction
    aujourd_hui = datetime.date.today()
    mois_suivant = aujourd_hui.replace(day=1) + datetime.timedelta(days=32)
    mois_affiches = set(zip(df_filtered['Année'], df_filtered['Mois']))
    for d in (mois_suivant, aujourd_hui):
        if (d.year, d.month) not in mois_affiches:
            with st.container(key=f"zone_mois_{d.year}_{d.month}_vide"):
                titre_mois(d.year, d.month)
                df_trans = st.session_state['transactions']
                nb_masquees = ((df_trans['Année'] == d.year) & (df_trans['Mois'] == d.month)).sum()
                if nb_masquees:
                    st.caption(f"{nb_masquees} transaction(s) masquée(s) par les filtres. Glissez ici une dépense habituelle.")
                else:
                    st.caption("Aucune transaction. Glissez ici une dépense habituelle.")

    if df_filtered.empty:
        st.info("Aucune transaction ne correspond aux critères de recherche actuels.")
    else:
        current_month_key = None
        
        for idx, row in df_filtered.iterrows():
            month_key = (row['Année'], row['Mois'])
            
            if month_key != current_month_key:
                current_month_key = month_key
                zone_mois = st.container(key=f"zone_mois_{row['Année']}_{row['Mois']}_{idx}")
                with zone_mois:
                    titre_mois(row['Année'], row['Mois'])
                
                    h_col1, h_col2, h_col3, h_col4, h_col5, h_col6, h_col7 = st.columns([1.2, 1.2, 2.5, 2, 2.5, 1.5, 1.0])
                    h_col1.markdown("**Date**")
                    h_col2.markdown("**Type**")
                    h_col3.markdown("**Compte(s)**")
                    h_col4.markdown("**Catégorie**")
                    h_col5.markdown("**Nom**")
                    h_col6.markdown("**Montant**")
                    h_col7.markdown("**Action**")
                    st.markdown("<hr style='margin: 0.2rem 0; border-color: #E5E7EB;'>", unsafe_allow_html=True)

            with zone_mois:
                if st.session_state.get('edit_trans_id') == row['ID']:
                    with st.form(key=f"edit_form_{row['ID']}"):
                        st.markdown("**Modifier la transaction**")
                        ec1, ec2, ec3 = st.columns(3)
                        new_date = ec1.date_input("Date", value=row['Date'])
                        new_type = ec2.selectbox("Type", ["Entrée", "Sortie", "Transfert"], index=["Entrée", "Sortie", "Transfert"].index(row['Type']))
                        new_montant = ec3.number_input("Montant (€)", value=float(row['Montant']), min_value=0.01)

                        ec4, ec5, ec6 = st.columns(3)
                        new_compte = ec4.selectbox("Compte", st.session_state['comptes'], index=st.session_state['comptes'].index(row['Compte']) if row['Compte'] in st.session_state['comptes'] else 0)
                    
                        if new_type == "Transfert":
                            default_cible = st.session_state['comptes'].index(row['Compte Cible']) if row['Compte Cible'] in st.session_state['comptes'] else 0
                            new_compte_cible = ec5.selectbox("Compte d'arrivée", st.session_state['comptes'], index=default_cible)
                            new_cat = "Virement interne"
                        else:
                            new_compte_cible = None
                            new_cat = ec5.selectbox("Catégorie", st.session_state['categories'], index=st.session_state['categories'].index(row['Catégorie']) if row['Catégorie'] in st.session_state['categories'] else 0)
                    
                        new_nom = ec6.text_input("Nom", value=row['Nom'])

                        col_b1, col_b2 = st.columns(2)
                        if col_b1.form_submit_button("✅ Enregistrer"):
                            idx_to_update = st.session_state['transactions'].index[st.session_state['transactions']['ID'] == row['ID']].tolist()[0]
                            st.session_state['transactions'].at[idx_to_update, 'Date'] = new_date
                            st.session_state['transactions'].at[idx_to_update, 'Jour'] = new_date.day
                            st.session_state['transactions'].at[idx_to_update, 'Mois'] = new_date.month
                            st.session_state['transactions'].at[idx_to_update, 'Année'] = new_date.year
                            st.session_state['transactions'].at[idx_to_update, 'Type'] = new_type
                            st.session_state['transactions'].at[idx_to_update, 'Compte'] = new_compte
                            st.session_state['transactions'].at[idx_to_update, 'Compte Cible'] = new_compte_cible
                            st.session_state['transactions'].at[idx_to_update, 'Catégorie'] = new_cat
                            st.session_state['transactions'].at[idx_to_update, 'Nom'] = new_nom
                            st.session_state['transactions'].at[idx_to_update, 'Montant'] = new_montant
                            st.session_state['edit_trans_id'] = None
                            sauvegarder_donnees()
                            st.rerun()
                        if col_b2.form_submit_button("❌ Annuler"):
                            st.session_state['edit_trans_id'] = None
                            st.rerun()
                else:
                    c1, c2, c3, c4, c5, c6, c7, c8 = st.columns([1.2, 1.2, 2.5, 2, 2.5, 1.5, 0.5, 0.5])
                    c1.write(f"{row['Jour']:02d}/{row['Mois']:02d}/{row['Année']}")
                
                    color_type = "#EF4444" if row['Type'] == 'Sortie' else ("#22C55E" if row['Type'] == 'Entrée' else "#3B82F6")
                    c2.markdown(f"<span style='color:{color_type}; font-weight:bold;'>{row['Type']}</span>", unsafe_allow_html=True)
                
                    if row['Type'] == 'Transfert':
                        c3.write(f"De: **{row['Compte']}** ➔ Vers: **{row['Compte Cible']}**")
                    else:
                        c3.write(f"{row['Compte']}")
                    
                    cat_color = st.session_state['category_colors'].get(row['Catégorie'], "#FFFFFF")
                    c4.markdown(f"<span style='color:{cat_color}; font-weight:bold;'>{row['Catégorie']}</span>", unsafe_allow_html=True)
                
                    c5.write(row['Nom'])
                
                    prefix_signe = "-" if row['Type'] == 'Sortie' else ("+" if row['Type'] == 'Entrée' else "")
                    c6.markdown(f"<span style='color:{color_type}; font-weight:bold;'>{prefix_signe}{row['Montant']:.2f} €</span>", unsafe_allow_html=True)
                
                    if c7.button("✏️", key=f"edit_{row['ID']}", help="Modifier cette transaction"):
                        st.session_state['edit_trans_id'] = row['ID']
                        st.rerun()
                
                    if c8.button("🗑️", key=f"del_{row['ID']}", help="Supprimer cette transaction"):
                        st.session_state['transactions'] = st.session_state['transactions'][
                            st.session_state['transactions']['ID'] != row['ID']
                        ]
                        sauvegarder_donnees()
                        st.toast("Transaction supprimée !")
                        st.rerun()

    afficher_panneau_habituelles(mois_dict, annees_dispos)


def afficher_parametres():
    """[OPTIMISATION MODULARITÉ] Logique de configuration des Paramètres."""
    st.header("Paramètres")
    
    st.subheader("🔒 Sécurité & Mot de passe")
    pwd_enabled = st.checkbox("Activer la protection par mot de passe au lancement", value=st.session_state.get('password_enabled', False))
    
    if pwd_enabled:
        col_pwd_1, col_pwd_2 = st.columns(2)
        with col_pwd_1:
            new_pwd = st.text_input("Définir ou modifier le mot de passe", type="password")
            if st.button("💾 Sauvegarder le mot de passe"):
                if new_pwd.strip() == "":
                    st.error("Le mot de passe ne peut pas être vide.")
                else:
                    # Stockage du hash SHA-256 uniquement
                    st.session_state['password_enabled'] = True
                    st.session_state['app_password'] = hacher_mot_de_passe(new_pwd)
                    sauvegarder_donnees()
                    st.success("Mot de passe mis à jour et haché en sécurité SHA-256 !")
        with col_pwd_2:
            nouveau_delai = st.number_input(
                "Verrouiller après (minutes d'inactivité)",
                min_value=1,
                max_value=120,
                value=st.session_state['delai_verrouillage'],
                step=1
            )
            if nouveau_delai != st.session_state['delai_verrouillage']:
                st.session_state['delai_verrouillage'] = nouveau_delai
                sauvegarder_donnees()
                st.toast("Délai de verrouillage mis à jour !")
                st.rerun()
    else:
        if st.session_state.get('password_enabled', False):
            if st.button("🔓 Désactiver la protection (Sauvegarder)"):
                st.session_state['password_enabled'] = False
                st.session_state['app_password'] = ""
                sauvegarder_donnees()
                st.success("Protection désactivée ! L'application est en accès libre.")
                st.rerun()
                
    st.divider()

    col_param1, col_param2 = st.columns(2)
    
    with col_param1:
        st.subheader("💳 Gestion des Comptes")
        
        st.write("**Définir les soldes de départ :**")
        soldes_modifies = False
        for cpt in st.session_state['comptes']:
            ancien_solde = float(st.session_state['soldes_initiaux'].get(cpt, 0.0))
            nouveau_solde = st.number_input(f"Solde initial - {cpt}", value=ancien_solde, step=100.0, key=f"init_{cpt}")
            if nouveau_solde != ancien_solde:
                st.session_state['soldes_initiaux'][cpt] = nouveau_solde
                soldes_modifies = True
                
        if soldes_modifies:
            sauvegarder_donnees()
            st.toast("Soldes de départ mis à jour !")

        st.divider()
        
        nouveau_compte = st.text_input("Ajouter un nouveau compte")
        if st.button("➕ Créer le compte"):
            if nouveau_compte and nouveau_compte not in st.session_state['comptes']:
                st.session_state['comptes'].append(nouveau_compte)
                st.session_state['soldes_initiaux'][nouveau_compte] = 0.0
                sauvegarder_donnees()
                st.success(f"Compte '{nouveau_compte}' créé avec succès !")
                st.rerun()
                
        st.divider()

        compte_a_supprimer = st.selectbox("Supprimer un compte", st.session_state['comptes'])
        if st.button("❌ Supprimer ce compte"):
            if len(st.session_state['comptes']) > 1:
                st.session_state['comptes'].remove(compte_a_supprimer)
                if compte_a_supprimer in st.session_state['soldes_initiaux']:
                    del st.session_state['soldes_initiaux'][compte_a_supprimer]
                sauvegarder_donnees()
                st.warning(f"Compte '{compte_a_supprimer}' supprimé !")
                st.rerun()
            else:
                st.error("Vous devez conserver au moins un compte.")

    with col_param2:
        st.subheader("🏷️ Gestion des Catégories & Couleurs")
        st.write("**Liste de vos catégories :**")
        
        categories_to_remove = []
        couleurs_modifiees = False
        
        h_col_nom, h_col_coul, h_col_sup = st.columns([2.5, 1, 1])
        h_col_nom.markdown("<span style='font-size:0.85rem; color:#6B7280;'>Nom</span>", unsafe_allow_html=True)
        h_col_coul.markdown("<span style='font-size:0.85rem; color:#6B7280;'>Couleur</span>", unsafe_allow_html=True)
        h_col_sup.markdown("<span style='font-size:0.85rem; color:#6B7280;'>Action</span>", unsafe_allow_html=True)
        
        for cat in st.session_state['categories']:
            col_nom, col_coul, col_sup = st.columns([2.5, 1, 1])
            
            with col_nom:
                st.markdown(f"<div style='margin-top: 8px; font-weight: 500;'>{cat}</div>", unsafe_allow_html=True)
            
            with col_coul:
                couleur_actuelle = st.session_state['category_colors'].get(cat, "#3B82F6")
                nouvelle_couleur = st.color_picker("Couleur", value=couleur_actuelle, key=f"color_{cat}", label_visibility="collapsed")
                if nouvelle_couleur != couleur_actuelle:
                    st.session_state['category_colors'][cat] = nouvelle_couleur
                    couleurs_modifiees = True
            
            with col_sup:
                if st.button("❌", key=f"del_cat_{cat}", help=f"Supprimer {cat}"):
                    categories_to_remove.append(cat)
                    
        if categories_to_remove:
            for cat in categories_to_remove:
                if len(st.session_state['categories']) > 1:
                    st.session_state['categories'].remove(cat)
                    if cat in st.session_state['category_colors']:
                        del st.session_state['category_colors'][cat]
                    sauvegarder_donnees()
                    st.toast(f"Catégorie '{cat}' supprimée !")
                else:
                    st.error("Vous devez conserver au moins une catégorie.")
            st.rerun()

        if couleurs_modifiees:
            sauvegarder_donnees()
            st.toast("Couleurs mises à jour !")
            st.rerun()

        st.divider()
        
        st.write("**Ajouter une nouvelle catégorie :**")
        col_cat_in, col_cat_col = st.columns([2.5, 2])
        
        with col_cat_in:
            nouvelle_cat = st.text_input("Nom de la catégorie", placeholder="Ex: Loisirs", label_visibility="collapsed")
        with col_cat_col:
            couleur_nouvelle_cat = st.color_picker("Couleur", value="#3B82F6", key="new_cat_color_picker", label_visibility="collapsed")
            
        if st.button("➕ Ajouter la catégorie"):
            if nouvelle_cat and nouvelle_cat not in st.session_state['categories']:
                st.session_state['categories'].append(nouvelle_cat)
                st.session_state['category_colors'][nouvelle_cat] = couleur_nouvelle_cat
                sauvegarder_donnees()
                st.success(f"Catégorie '{nouvelle_cat}' ajoutée !")
                st.rerun()
            elif nouvelle_cat in st.session_state['categories']:
                st.warning("Cette catégorie existe déjà.")
                
        st.divider()

        st.subheader("💾 Exporter vos données")
        if not st.session_state['transactions'].empty:
            csv_data = st.session_state['transactions'].to_csv(index=False).encode('utf-8')
            st.download_button(
                label="📥 Télécharger mes transactions (CSV)",
                data=csv_data,
                file_name=f'transactions_bancaires_{datetime.date.today()}.csv',
                mime='text/csv',
            )
        else:
            st.info("Aucune donnée à exporter pour le moment.")
            
        st.divider()
        st.subheader("⚠️ Zone de danger")
        if st.button("🚨 Effacer toutes les transactions"):
            st.session_state['transactions'] = pd.DataFrame(
                columns=['ID', 'Date', 'Jour', 'Mois', 'Année', 'Type', 'Compte', 'Compte Cible', 'Catégorie', 'Nom', 'Montant']
            )
            sauvegarder_donnees()
            st.success("Toutes les données ont été réinitialisées.")
            st.rerun()

# ==========================================
# 7. EXÉCUTION DE L'APPLICATION
# ==========================================
if st.session_state['password_enabled']:
    col_titre, col_verrou = st.columns([7, 1], vertical_alignment="bottom")
    col_titre.title("💰 Mon Gestionnaire de Finances")
    if col_verrou.button("🔒 Verrouiller", width="stretch"):
        verrouiller()
        st.rerun()
else:
    st.title("💰 Mon Gestionnaire de Finances")

df = st.session_state['transactions']
mois_dict = {
    1: "Janvier", 2: "Février", 3: "Mars", 4: "Avril", 5: "Mai", 6: "Juin", 
    7: "Juillet", 8: "Août", 9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre"
}

# Message laissé par l'action précédente (affiché ici pour survivre au st.rerun())
if 'notification' in st.session_state:
    message, icone = st.session_state.pop('notification')
    st.toast(message, icon=icone)

# Rendu de la barre d'onglets principale
tab1, tab2, tab3 = st.tabs(["📊 Dashboard", "📝 Transactions", "⚙️ Paramètres"])

with tab1:
    afficher_dashboard(df, mois_dict)

with tab2:
    afficher_transactions(df, mois_dict)

with tab3:
    afficher_parametres()