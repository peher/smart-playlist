/* zikPR — Internationalization (FR / EN / ES / DE) */
(function (global) {
  'use strict';

  const STORAGE_KEY = 'smartpl_lang';
  const LANGS = {
    fr: { code: 'fr', short: 'FR', label: 'Français', flag: '🇫🇷', locale: 'fr-FR' },
    en: { code: 'en', short: 'EN', label: 'English',  flag: '🇬🇧', locale: 'en-US' },
    es: { code: 'es', short: 'ES', label: 'Español',  flag: '🇪🇸', locale: 'es-ES' },
    de: { code: 'de', short: 'DE', label: 'Deutsch',  flag: '🇩🇪', locale: 'de-DE' },
  };
  const SUPPORTED = Object.keys(LANGS);

  // Exact-phrase dictionary: French source -> { en, es, de }
  const DICT = {
    // Page & Login
    "zikPR — Bibliothèque musicale": { en: "zikPR — Music Library", es: "zikPR — Biblioteca musical", de: "zikPR — Musikbibliothek" },
    "Connectez-vous pour accéder à votre bibliothèque musicale.": { en: "Sign in to access your music library.", es: "Inicia sesión para acceder a tu biblioteca musical.", de: "Melde dich an, um auf deine Musikbibliothek zuzugreifen." },
    "Nom d'utilisateur": { en: "Username", es: "Nombre de usuario", de: "Benutzername" },
    "Mot de passe": { en: "Password", es: "Contraseña", de: "Passwort" },
    "Se connecter": { en: "Sign in", es: "Iniciar sesión", de: "Anmelden" },
    "Authentification requise.": { en: "Authentication required.", es: "Autenticación requerida.", de: "Anmeldung erforderlich." },

    // Header, Navigation & Menu
    "Afficher / masquer la liste des artistes": { en: "Show / hide artist sidebar", es: "Mostrar / ocultar lista de artistas", de: "Künstlerliste ein-/ausblenden" },
    "Accueil — Bibliothèque": { en: "Home — Library", es: "Inicio — Biblioteca", de: "Startseite — Bibliothek" },
    "Explorateur": { en: "Explorer", es: "Explorador", de: "Explorer" },
    "Tableau de bord": { en: "Dashboard", es: "Panel", de: "Dashboard" },
    "Playlists": { en: "Playlists", es: "Playlists", de: "Playlists" },
    "Générateur": { en: "Generator", es: "Generador", de: "Generator" },
    "Rechercher… (/)": { en: "Search… (/)", es: "Buscar… (/)", de: "Suchen… (/)" },
    "Voir qui écoute quoi en ce moment": { en: "See who is listening right now", es: "Ver quién está escuchando ahora", de: "Sehen, wer gerade was hört" },
    "En écoute": { en: "Listening", es: "Escuchando", de: "Hört zu" },
    "Salons d'écoute commune & diffusion en direct": { en: "Listening rooms & live broadcast", es: "Salas de escucha y emisión en directo", de: "Gemeinsame Hörräume & Live-Stream" },
    "Salons": { en: "Rooms", es: "Salas", de: "Räume" },
    "Chargement…": { en: "Loading…", es: "Cargando…", de: "Wird geladen…" },
    "Menu & paramètres": { en: "Menu & settings", es: "Menú y ajustes", de: "Menü & Einstellungen" },
    "⚙ Menu ▾": { en: "⚙ Menu ▾", es: "⚙ Menú ▾", de: "⚙ Menü ▾" },
    "Langue": { en: "Language", es: "Idioma", de: "Sprache" },
    "Changer de langue": { en: "Switch language", es: "Cambiar idioma", de: "Sprache wechseln" },
    "📊 Journal des écoutes": { en: "📊 Play history", es: "📊 Historial de reproducción", de: "📊 Wiedergabeprotokoll" },
    "🔊 Enceintes Alexa (Echo)": { en: "🔊 Alexa speakers (Echo)", es: "🔊 Altavoces Alexa (Echo)", de: "🔊 Alexa-Lautsprecher (Echo)" },
    "🩺 Audit de la bibliothèque": { en: "🩺 Library audit", es: "🩺 Auditoría de la biblioteca", de: "🩺 Bibliotheksprüfung" },
    "⟳ Scanner la bibliothèque": { en: "⟳ Scan library", es: "⟳ Escanear biblioteca", de: "⟳ Bibliothek scannen" },
    "👥 Gérer les utilisateurs": { en: "👥 Manage users", es: "👥 Gestionar usuarios", de: "👥 Benutzer verwalten" },
    "🎯 Blind Test musical": { en: "🎯 Music Blind Test", es: "🎯 Blind Test musical", de: "🎯 Musik-Blindtest" },
    "🔗 Mes liens partagés (invités)": { en: "🔗 My guest share links", es: "🔗 Mis enlaces compartidos", de: "🔗 Meine Gast-Freigabelinks" },
    "📲 Installer l'application": { en: "📲 Install app", es: "📲 Instalar aplicación", de: "📲 App installieren" },
    "↻ Actualiser les données": { en: "↻ Refresh data", es: "↻ Actualizar datos", de: "↻ Daten aktualisieren" },
    "☀️ Basculer thème clair/sombre": { en: "☀️ Toggle light/dark theme", es: "☀️ Cambiar tema claro/oscuro", de: "☀️ Hell-/Dunkelmodus wechseln" },
    "🌙 Passer en mode sombre": { en: "🌙 Switch to dark mode", es: "🌙 Cambiar a modo oscuro", de: "🌙 Zum Dunkelmodus wechseln" },
    "☀️ Passer en mode clair": { en: "☀️ Switch to light mode", es: "☀️ Cambiar a modo claro", de: "☀️ Zum Hellmodus wechseln" },
    "🔑 Changer mon mot de passe": { en: "🔑 Change my password", es: "🔑 Cambiar mi contraseña", de: "🔑 Mein Passwort ändern" },
    "⏻ Déconnexion": { en: "⏻ Sign out", es: "⏻ Cerrar sesión", de: "⏻ Abmelden" },

    // Sidebar & Now Playing
    "Artistes": { en: "Artists", es: "Artistas", de: "Künstler" },
    "Masquer la barre latérale": { en: "Hide sidebar", es: "Ocultar barra lateral", de: "Seitenleiste ausblenden" },
    "Filtrer les artistes…": { en: "Filter artists…", es: "Filtrar artistas…", de: "Künstler filtern…" },
    "En cours d'écoute": { en: "Now playing", es: "Reproduciendo ahora", de: "Wird gerade gehört" },
    "Masquer la barre": { en: "Hide bar", es: "Ocultar barra", de: "Leiste ausblenden" },
    "Masquer": { en: "Hide", es: "Ocultar", de: "Ausblenden" },
    "à l'instant": { en: "just now", es: "ahora mismo", de: "gerade eben" },
    "il y a 1 min": { en: "1 min ago", es: "hace 1 min", de: "vor 1 Min." },
    "Ouvrir le salon": { en: "Open room", es: "Abrir sala", de: "Raum öffnen" },
    "Rejoindre ce salon synchronisé": { en: "Join this synced room", es: "Unirse a esta sala sincronizada", de: "Diesem synchronen Raum beitreten" },
    "📻 Ouvrir": { en: "📻 Open", es: "📻 Abrir", de: "📻 Öffnen" },
    "📻 Rejoindre": { en: "📻 Join", es: "📻 Unirse", de: "📻 Beitreten" },
    "Écouter ce que X écoute": { en: "Listen along", es: "Escuchar lo mismo", de: "Mithören" },
    "Lancer une radio infinie depuis ce morceau": { en: "Start infinite radio from this track", es: "Iniciar radio infinita desde esta pista", de: "Endlos-Radio ab diesem Titel starten" },

    // Dashboard / Overview
    "Carte acoustique interactive": { en: "Interactive acoustic map", es: "Mapa acústico interactivo", de: "Interaktive Akustikkarte" },
    "X:": { en: "X:", es: "X:", de: "X:" },
    "Y:": { en: "Y:", es: "Y:", de: "Y:" },
    "Couleur:": { en: "Color:", es: "Color:", de: "Farbe:" },
    "BPM": { en: "BPM", es: "BPM", de: "BPM" },
    "Énergie": { en: "Energy", es: "Energía", de: "Energie" },
    "Énerg": { en: "Energy", es: "Energ.", de: "Energ." },
    "Brillance": { en: "Brightness", es: "Brillo", de: "Brillanz" },
    "Groove": { en: "Groove", es: "Groove", de: "Groove" },
    "Acoustique": { en: "Acoustic", es: "Acústica", de: "Akustik" },
    "Vocal": { en: "Vocal", es: "Vocal", de: "Gesang" },
    "Densité": { en: "Density", es: "Densidad", de: "Dichte" },
    "Mode (Maj/Min)": { en: "Mode (Maj/Min)", es: "Modo (May/Men)", de: "Modus (Dur/Moll)" },
    "Genre": { en: "Genre", es: "Género", de: "Genre" },
    "Survolez un point pour inspecter ; cliquez pour trouver les morceaux similaires.": { en: "Hover a point to inspect; click to find similar tracks.", es: "Pasa el cursor para inspeccionar; haz clic para buscar pistas similares.", de: "Punkt überfahren zum Prüfen; klicken für ähnliche Titel." },
    "Roue de Camelot (Tonalités v2) & Profil radar": { en: "Camelot Wheel (v2 Keys) & Radar Profile", es: "Rueda de Camelot (Tonalidades v2) y Perfil radar", de: "Camelot-Rad (v2-Tonarten) & Radarprofil" },
    "Distribution des BPM": { en: "BPM distribution", es: "Distribución de BPM", de: "BPM-Verteilung" },
    "Distribution de l'Énergie": { en: "Energy distribution", es: "Distribución de energía", de: "Energieverteilung" },
    "Répartition par décennie": { en: "Breakdown by decade", es: "Distribución por década", de: "Verteilung nach Jahrzehnt" },
    "Genres principaux": { en: "Top genres", es: "Géneros principales", de: "Top-Genres" },
    "(cliquez sur un genre pour filtrer l'explorateur)": { en: "(click a genre to filter Explorer)", es: "(haz clic en un género para filtrar el Explorador)", de: "(Genre anklicken, um im Explorer zu filtern)" },
    "Titres indexés": { en: "Indexed tracks", es: "Pistas indexadas", de: "Indexierte Titel" },
    "Analyse audio": { en: "Audio analysis", es: "Análisis de audio", de: "Audioanalyse" },
    "Volume & Durée": { en: "Size & Duration", es: "Tamaño y duración", de: "Größe & Dauer" },
    "Playlists en base": { en: "Saved playlists", es: "Playlists guardadas", de: "Gespeicherte Playlists" },
    "Prêtes à explorer / exporter": { en: "Ready to browse / export", es: "Listas para explorar / exportar", de: "Bereit zum Durchsuchen / Exportieren" },
    "Tempo & Énergie moy.": { en: "Avg. Tempo & Energy", es: "Tempo y energía med.", de: "Ø Tempo & Energie" },
    "Texture moyenne (v2)": { en: "Avg. texture (v2)", es: "Textura media (v2)", de: "Ø Textur (v2)" },
    "En attente d’analyses v2": { en: "Awaiting v2 analysis", es: "Esperando análisis v2", de: "Wartet auf v2-Analyse" },
    "Aucun titre analysé pour afficher la carte.": { en: "No analyzed tracks to display on the map.", es: "No hay pistas analizadas para mostrar el mapa.", de: "Keine analysierten Titel für die Karte vorhanden." },
    "Aucune donnée": { en: "No data", es: "Sin datos", de: "Keine Daten" },
    "Ext: Maj": { en: "Out: Maj", es: "Ext: May", de: "Außen: Dur" },
    "Int: Min": { en: "In: Min", es: "Int: Men", de: "Innen: Moll" },
    "Courbe bleue : Énergie (0-1) | Pointillés ambre : BPM (55-190)": { en: "Blue curve: Energy (0-1) | Amber dashed: BPM (55-190)", es: "Curva azul: Energía (0-1) | Punteado ámbar: BPM (55-190)", de: "Blaue Kurve: Energie (0–1) | Gelb gestrichelt: BPM (55–190)" },

    // Library Subnav & Quick Mixes
    "Albums": { en: "Albums", es: "Álbumes", de: "Alben" },
    "Favoris ♥": { en: "Favorites ♥", es: "Favoritos ♥", de: "Favoriten ♥" },
    "Écoutés récemment": { en: "Recently played", es: "Escuchados recientemente", de: "Zuletzt gehört" },
    "Mes stats ✨": { en: "My stats ✨", es: "Mis estadísticas ✨", de: "Meine Stats ✨" },
    "Pépites 📌": { en: "Gems 📌", es: "Joyas 📌", de: "Perlen 📌" },
    "Mix Duo 🤝": { en: "Duo Mix 🤝", es: "Mix Dúo 🤝", de: "Duo-Mix 🤝" },
    "Rétro 📅": { en: "Time Machine 📅", es: "Retro 📅", de: "Zeitreise 📅" },
    "Hors-ligne ✈️": { en: "Offline ✈️", es: "Sin conexión ✈️", de: "Offline ✈️" },
    "Mix 1 clic :": { en: "1-click mix:", es: "Mix 1 clic:", de: "1-Klick-Mix:" },
    "🌙 Calme": { en: "🌙 Chill", es: "🌙 Calma", de: "🌙 Entspannt" },
    "⚡ Énergique": { en: "⚡ Energetic", es: "⚡ Enérgico", de: "⚡ Energetisch" },
    "🎉 Soirée": { en: "🎉 Party", es: "🎉 Fiesta", de: "🎉 Party" },
    "🌌 Nocturne": { en: "🌌 Late Night", es: "🌌 Nocturno", de: "🌌 Nachts" },
    "🎯 Focus": { en: "🎯 Focus", es: "🎯 Enfoque", de: "🎯 Fokus" },
    "🎸 Acoustique": { en: "🎸 Acoustic", es: "🎸 Acústico", de: "🎸 Akustisch" },
    "♥ Mix favoris": { en: "♥ Favorites Mix", es: "♥ Mix favoritos", de: "♥ Favoriten-Mix" },
    "🧭 Oubliés": { en: "🧭 Forgotten", es: "🧭 Olvidados", de: "🧭 Vergessen" },
    "🆕 Nouveautés": { en: "🆕 New additions", es: "🆕 Novedades", de: "🆕 Neuzugänge" },
    "🎲 Album surprise": { en: "🎲 Surprise album", es: "🎲 Álbum sorpresa", de: "🎲 Überraschungsalbum" },
    "🎯 Blind Test": { en: "🎯 Blind Test", es: "🎯 Blind Test", de: "🎯 Blindtest" },

    // Library Albums / Artists / Detail
    "Rechercher un album ou un artiste…": { en: "Search an album or artist…", es: "Buscar un álbum o artista…", de: "Album oder Künstler suchen…" },
    "Rechercher un artiste…": { en: "Search an artist…", es: "Buscar un artista…", de: "Künstler suchen…" },
    "Aléatoires (découverte)": { en: "Random (discovery)", es: "Aleatorios (descubrimiento)", de: "Zufällig (Entdeckung)" },
    "Ajoutés récemment": { en: "Recently added", es: "Añadidos recientemente", de: "Zuletzt hinzugefügt" },
    "Par artiste (A→Z)": { en: "By artist (A→Z)", es: "Por artista (A→Z)", de: "Nach Künstler (A→Z)" },
    "Par album (A→Z)": { en: "By album (A→Z)", es: "Por álbum (A→Z)", de: "Nach Album (A→Z)" },
    "Année (récent → ancien)": { en: "Year (newest → oldest)", es: "Año (reciente → antiguo)", de: "Jahr (neu → alt)" },
    "Année (ancien → récent)": { en: "Year (oldest → newest)", es: "Año (antiguo → reciente)", de: "Jahr (alt → neu)" },
    "Aucun album trouvé.": { en: "No albums found.", es: "No se encontraron álbumes.", de: "Keine Alben gefunden." },
    "Aucun artiste trouvé.": { en: "No artists found.", es: "No se encontraron artistas.", de: "Keine Künstler gefunden." },
    "Rechercher": { en: "Search", es: "Buscar", de: "Suchen" },
    "← Retour": { en: "← Back", es: "← Volver", de: "← Zurück" },
    "▶ Lire l'album": { en: "▶ Play album", es: "▶ Reproducir álbum", de: "▶ Album abspielen" },
    "⤵ Lire ensuite": { en: "⤵ Play next", es: "⤵ Reproducir después", de: "⤵ Als Nächstes" },
    "↓ Télécharger l'album (ZIP)": { en: "↓ Download album (ZIP)", es: "↓ Descargar álbum (ZIP)", de: "↓ Album herunterladen (ZIP)" },
    "+ Ajouter à la file": { en: "+ Add to queue", es: "+ Añadir a la cola", de: "+ Zur Warteschlange" },
    "+ Ajouter à une playlist": { en: "+ Add to playlist", es: "+ Añadir a una playlist", de: "+ Zu Playlist hinzufügen" },
    "🔗 Lien": { en: "🔗 Link", es: "🔗 Enlace", de: "🔗 Link" },
    "🌐 Invité": { en: "🌐 Guest", es: "🌐 Invitado", de: "🌐 Gast-Link" },
    "📌 Pépite": { en: "📌 Gem", es: "📌 Joya", de: "📌 Perle" },
    "✈️ Hors-ligne": { en: "✈️ Offline", es: "✈️ Sin conexión", de: "✈️ Offline" },
    "✈️ En cache ✓": { en: "✈️ Cached ✓", es: "✈️ En caché ✓", de: "✈️ Gespeichert ✓" },
    "♥ Dans mes favoris": { en: "♥ In my favorites", es: "♥ En mis favoritos", de: "♥ In Favoriten" },
    "♡ Ajouter aux favoris": { en: "♡ Add to favorites", es: "♡ Añadir a favoritos", de: "♡ Zu Favoriten" },
    "♥ Artiste favori": { en: "♥ Favorite artist", es: "♥ Artista favorito", de: "♥ Lieblingskünstler" },
    "Radio acoustique autour de cet artiste": { en: "Acoustic radio based on this artist", es: "Radio acústica basada en este artista", de: "Akustik-Radio zu diesem Künstler" },
    "Envoyer cet album vers vos enceintes Amazon Echo": { en: "Send this album to your Amazon Echo speakers", es: "Enviar este álbum a tus altavoces Amazon Echo", de: "Dieses Album an deine Amazon Echo-Lautsprecher senden" },
    "Insérer cet album juste après le titre en cours": { en: "Insert this album right after current track", es: "Insertar este álbum justo después de la pista actual", de: "Dieses Album direkt nach dem aktuellen Titel einfügen" },
    "Télécharger tous les MP3 de l'album (+ pochette) en archive ZIP": { en: "Download all album MP3s (+ cover) as ZIP", es: "Descargar todos los MP3 del álbum (+ portada) en ZIP", de: "Alle MP3s des Albums (+ Cover) als ZIP herunterladen" },
    "Copier un lien direct vers cet album": { en: "Copy direct link to this album", es: "Copiar enlace directo a este álbum", de: "Direktlink zu diesem Album kopieren" },
    "Recommander cet album sur le Mur des pépites": { en: "Recommend this album on the Gems Wall", es: "Recomendar este álbum en el Muro de joyas", de: "Dieses Album an der Perlenwand empfehlen" },
    "Mettre cet album en cache pour l'écoute hors-ligne": { en: "Cache this album for offline listening", es: "Guardar este álbum en caché para escuchar sin conexión", de: "Dieses Album für Offline-Wiedergabe speichern" },
    "Envoyer cet artiste vers vos enceintes Amazon Echo": { en: "Send this artist to your Amazon Echo speakers", es: "Enviar este artista a tus altavoces Amazon Echo", de: "Diesen Künstler an deine Amazon Echo-Lautsprecher senden" },
    "Copier un lien direct vers cet artiste": { en: "Copy direct link to this artist", es: "Copiar enlace directo a este artista", de: "Direktlink zu diesem Künstler kopieren" },
    "▶ Tout écouter": { en: "▶ Play all", es: "▶ Reproducir todo", de: "▶ Alle abspielen" },
    "Aucun favori pour le moment (cliquez sur ♥ sur un titre ou un album, ou mettez une étoile dans DSub).": { en: "No favorites yet (click ♥ on a track or album, or star items in DSub).", es: "Sin favoritos todavía (haz clic en ♥ en una pista o álbum, o marca con estrella en DSub).", de: "Noch keine Favoriten (klicke auf ♥ bei einem Titel oder Album oder markiere sie in DSub)." },
    "Aucune écoute enregistrée pour le moment.": { en: "No plays recorded yet.", es: "Ninguna reproducción registrada aún.", de: "Noch keine Wiedergaben aufgezeichnet." },
    "▶ Réécouter": { en: "▶ Replay", es: "▶ Volver a escuchar", de: "▶ Erneut abspielen" },
    "Écouté le": { en: "Played on", es: "Escuchado el", de: "Gehört am" },
    "Artiste inconnu": { en: "Unknown artist", es: "Artista desconocido", de: "Unbekannter Künstler" },
    "Album inconnu": { en: "Unknown album", es: "Álbum desconocido", de: "Unbekanntes Album" },
    "(Sans titre)": { en: "(Untitled)", es: "(Sin título)", de: "(Ohne Titel)" },
    "Sans titre": { en: "Untitled", es: "Sin título", de: "Ohne Titel" },

    // Explorer
    "Rechercher artiste, titre, album…": { en: "Search artist, title, album…", es: "Buscar artista, título, álbum…", de: "Künstler, Titel, Album suchen…" },
    "Tous les genres": { en: "All genres", es: "Todos los géneros", de: "Alle Genres" },
    "BPM min": { en: "Min BPM", es: "BPM mín", de: "Min. BPM" },
    "BPM max": { en: "Max BPM", es: "BPM máx", de: "Max. BPM" },
    "Énerg min": { en: "Min energy", es: "Energ. mín", de: "Min. Energ." },
    "Énergie minimum (0.0 à 1.0)": { en: "Minimum energy (0.0 to 1.0)", es: "Energía mínima (0.0 a 1.0)", de: "Minimale Energie (0.0 bis 1.0)" },
    "Énerg max": { en: "Max energy", es: "Energ. máx", de: "Max. Energ." },
    "Énergie maximum (0.0 à 1.0)": { en: "Maximum energy (0.0 to 1.0)", es: "Energía máxima (0.0 a 1.0)", de: "Maximale Energie (0.0 bis 1.0)" },
    "Année ≥": { en: "Year ≥", es: "Año ≥", de: "Jahr ≥" },
    "Année ≤": { en: "Year ≤", es: "Año ≤", de: "Jahr ≤" },
    "Mode : tous": { en: "Mode: all", es: "Modo: todos", de: "Modus: alle" },
    "Majeur": { en: "Major", es: "Mayor", de: "Dur" },
    "Mineur": { en: "Minor", es: "Menor", de: "Moll" },
    "Texture : toutes": { en: "Texture: all", es: "Textura: todas", de: "Textur: alle" },
    "Acoustique (≥ 0.55)": { en: "Acoustic (≥ 0.55)", es: "Acústica (≥ 0.55)", de: "Akustisch (≥ 0.55)" },
    "Électronique / compressé (≤ 0.45)": { en: "Electronic / compressed (≤ 0.45)", es: "Electrónica / comprimida (≤ 0.45)", de: "Elektronisch / komprimiert (≤ 0.45)" },
    "Voix : toutes": { en: "Vocals: all", es: "Voz: todas", de: "Gesang: alle" },
    "Plutôt instrumental (≤ 0.42)": { en: "Mostly instrumental (≤ 0.42)", es: "Más instrumental (≤ 0.42)", de: "Eher instrumental (≤ 0.42)" },
    "Plutôt vocal (≥ 0.50)": { en: "Mostly vocal (≥ 0.50)", es: "Más vocal (≥ 0.50)", de: "Eher vokal (≥ 0.50)" },
    "Timbre : tous": { en: "Timbre: all", es: "Timbre: todos", de: "Klangfarbe: alle" },
    "Sombre / chaud (≤ 0.35)": { en: "Dark / warm (≤ 0.35)", es: "Oscuro / cálido (≤ 0.35)", de: "Dunkel / warm (≤ 0.35)" },
    "Brillant (≥ 0.55)": { en: "Bright (≥ 0.55)", es: "Brillante (≥ 0.55)", de: "Hell / brillant (≥ 0.55)" },
    "Analyse : tous": { en: "Analysis: all", es: "Análisis: todos", de: "Analyse: alle" },
    "Analysés (v1+v2)": { en: "Analyzed (v1+v2)", es: "Analizados (v1+v2)", de: "Analysiert (v1+v2)" },
    "v2 enrichi": { en: "v2 enriched", es: "v2 enriquecido", de: "v2 erweitert" },
    "Non analysés": { en: "Not analyzed", es: "Sin analizar", de: "Nicht analysiert" },
    "Playlists : tous": { en: "Playlists: all", es: "Playlists: todas", de: "Playlists: alle" },
    "Inédits (hors playlists)": { en: "Unused (not in playlists)", es: "Inéditos (fuera de playlists)", de: "Unbenutzt (nicht in Playlists)" },
    "Déjà en playlist (★)": { en: "Already in playlist (★)", es: "Ya en playlist (★)", de: "Bereits in Playlist (★)" },
    "Filtrer": { en: "Filter", es: "Filtrar", de: "Filtern" },
    "Réinitialiser": { en: "Reset", es: "Restablecer", de: "Zurücksetzen" },
    "Artiste": { en: "Artist", es: "Artista", de: "Künstler" },
    "Titre": { en: "Title", es: "Título", de: "Titel" },
    "Titres": { en: "Tracks", es: "Pistas", de: "Titel" },
    "Album": { en: "Album", es: "Álbum", de: "Album" },
    "Année": { en: "Year", es: "Año", de: "Jahr" },
    "Tonalité": { en: "Key", es: "Tonalidad", de: "Tonart" },
    "Durée": { en: "Duration", es: "Duración", de: "Dauer" },
    "← Précédent": { en: "← Previous", es: "← Anterior", de: "← Zurück" },
    "Suivant →": { en: "Next →", es: "Siguiente →", de: "Weiter →" },
    "Aucun résultat": { en: "No results", es: "Sin resultados", de: "Keine Ergebnisse" },

    // Track row action tooltips
    "Écouter": { en: "Play", es: "Reproducir", de: "Abspielen" },
    "▶ Écouter": { en: "▶ Play", es: "▶ Reproducir", de: "▶ Abspielen" },
    "▶ Lire": { en: "▶ Play", es: "▶ Reproducir", de: "▶ Abspielen" },
    "Lire ensuite": { en: "Play next", es: "Reproducir después", de: "Als Nächstes abspielen" },
    "Ajouter à la file": { en: "Add to queue", es: "Añadir a la cola", de: "Zur Warteschlange hinzufügen" },
    "Ajouter à la file de lecture": { en: "Add to playback queue", es: "Añadir a la cola de reproducción", de: "Zur Wiedergabeliste hinzufügen" },
    "Ajouter à une playlist": { en: "Add to playlist", es: "Añadir a una playlist", de: "Zu Playlist hinzufügen" },
    "Télécharger ce MP3": { en: "Download this MP3", es: "Descargar este MP3", de: "Diese MP3 herunterladen" },
    "Partager ce morceau": { en: "Share this track", es: "Compartir esta pista", de: "Diesen Titel teilen" },
    "Ajouter aux favoris": { en: "Add to favorites", es: "Añadir a favoritos", de: "Zu Favoriten hinzufügen" },
    "Retirer des favoris": { en: "Remove from favorites", es: "Quitar de favoritos", de: "Aus Favoriten entfernen" },
    "Afficher les morceaux acoustiquement les plus proches": { en: "Show acoustically closest tracks", es: "Mostrar pistas acústicamente más cercanas", de: "Akustisch ähnlichste Titel anzeigen" },
    "Similaires": { en: "Similar", es: "Similares", de: "Ähnliche" },
    "Proximité": { en: "Match", es: "Similitud", de: "Ähnlichkeit" },
    "∞ Radio infinie": { en: "∞ Infinite Radio", es: "∞ Radio infinita", de: "∞ Endlos-Radio" },
    "Lancer la Radio infinie (Auto-DJ) à partir de ce titre": { en: "Start Infinite Radio (Auto-DJ) from this track", es: "Iniciar Radio infinita (Auto-DJ) desde esta pista", de: "Endlos-Radio (Auto-DJ) ab diesem Titel starten" },
    "Recherche des titres acoustiquement proches…": { en: "Finding acoustically similar tracks…", es: "Buscando pistas acústicamente similares…", de: "Suche akustisch ähnliche Titel…" },

    // Playlists
    "Mes playlists": { en: "My playlists", es: "Mis playlists", de: "Meine Playlists" },
    "Créer une playlist dynamique basée sur des règles": { en: "Create a rule-based smart playlist", es: "Crear una playlist dinámica basada en reglas", de: "Regelbasierte dynamische Playlist erstellen" },
    "+ Dynamique ⚡": { en: "+ Smart ⚡", es: "+ Dinámica ⚡", de: "+ Dynamisch ⚡" },
    "Filtrer les playlists…": { en: "Filter playlists…", es: "Filtrar playlists…", de: "Playlists filtern…" },
    "Ordre de tri des playlists": { en: "Playlist sort order", es: "Orden de las playlists", de: "Sortierreihenfolge der Playlists" },
    "Nom (A → Z)": { en: "Name (A → Z)", es: "Nombre (A → Z)", de: "Name (A → Z)" },
    "Nom (Z → A)": { en: "Name (Z → A)", es: "Nombre (Z → A)", de: "Name (Z → A)" },
    "Récentes": { en: "Recent", es: "Recientes", de: "Neueste" },
    "Nb titres ↓": { en: "Track count ↓", es: "N.º pistas ↓", de: "Titelanzahl ↓" },
    "Sélectionnez une playlist à gauche pour voir sa courbe BPM/énergie, son profil acoustique et ses pistes.": { en: "Select a playlist on the left to view its BPM/energy curve, acoustic profile, and tracks.", es: "Selecciona una playlist a la izquierda para ver su curva BPM/energía, perfil acústico y pistas.", de: "Wähle links eine Playlist aus, um BPM-/Energiekurve, Akustikprofil und Titel zu sehen." },
    "Aucune playlist": { en: "No playlists", es: "Sin playlists", de: "Keine Playlists" },
    "Chargement de la playlist…": { en: "Loading playlist…", es: "Cargando playlist…", de: "Playlist wird geladen…" },
    "⚡ Dynamique": { en: "⚡ Smart", es: "⚡ Dinámica", de: "⚡ Dynamisch" },
    "🔒 Privée": { en: "🔒 Private", es: "🔒 Privada", de: "🔒 Privat" },
    "🌐 Publique": { en: "🌐 Public", es: "🌐 Pública", de: "🌐 Öffentlich" },
    "🤝 Collaborative": { en: "🤝 Collaborative", es: "🤝 Colaborativa", de: "🤝 Kollaborativ" },
    "Playlist privée": { en: "Private playlist", es: "Playlist privada", de: "Private Playlist" },
    "Playlist dynamique (règles)": { en: "Smart playlist (rules)", es: "Playlist dinámica (reglas)", de: "Dynamische Playlist (Regeln)" },
    "Playlist collaborative": { en: "Collaborative playlist", es: "Playlist colaborativa", de: "Kollaborative Playlist" },
    "Visible uniquement par vous et les admins": { en: "Visible only to you and admins", es: "Visible solo para ti y administradores", de: "Nur für dich und Admins sichtbar" },
    "Visible par tous les utilisateurs": { en: "Visible to all users", es: "Visible para todos los usuarios", de: "Für alle Benutzer sichtbar" },
    "Évaluée dynamiquement à chaque ouverture": { en: "Dynamically evaluated on every open", es: "Evaluada dinámicamente al abrir", de: "Wird bei jedem Öffnen dynamisch aktualisiert" },
    "Tous les utilisateurs peuvent ajouter des titres": { en: "All users can add tracks", es: "Todos los usuarios pueden añadir pistas", de: "Alle Benutzer können Titel hinzufügen" },
    "Écouter à partir de cette piste": { en: "Play from this track", es: "Reproducir desde esta pista", de: "Ab diesem Titel abspielen" },
    "Retirer cette piste de la playlist": { en: "Remove this track from playlist", es: "Quitar esta pista de la playlist", de: "Diesen Titel aus Playlist entfernen" },
    "▶ Lire la playlist": { en: "▶ Play playlist", es: "▶ Reproducir playlist", de: "▶ Playlist abspielen" },
    "Envoyer cette playlist vers vos enceintes Amazon Echo": { en: "Send this playlist to your Amazon Echo speakers", es: "Enviar esta playlist a tus altavoces Amazon Echo", de: "Diese Playlist an deine Amazon Echo-Lautsprecher senden" },
    "↻ Rafraîchir": { en: "↻ Refresh", es: "↻ Actualizar", de: "↻ Aktualisieren" },
    "Recalculer la sélection dynamique": { en: "Recalculate smart selection", es: "Recalcular selección dinámica", de: "Dynamische Auswahl neu berechnen" },
    "✎ Règles": { en: "✎ Rules", es: "✎ Reglas", de: "✎ Regeln" },
    "↓ Télécharger (ZIP)": { en: "↓ Download (ZIP)", es: "↓ Descargar (ZIP)", de: "↓ Herunterladen (ZIP)" },
    "Télécharger tous les MP3 de la playlist (+ M3U8) en archive ZIP": { en: "Download all playlist MP3s (+ M3U8) as ZIP", es: "Descargar todos los MP3 de la playlist (+ M3U8) en ZIP", de: "Alle MP3s der Playlist (+ M3U8) als ZIP herunterladen" },
    "↓ M3U8 (relatif)": { en: "↓ M3U8 (relative)", es: "↓ M3U8 (relativo)", de: "↓ M3U8 (relativ)" },
    "↓ M3U8 (absolu)": { en: "↓ M3U8 (absolute)", es: "↓ M3U8 (absoluto)", de: "↓ M3U8 (absolut)" },
    "Copier un lien direct vers cette playlist": { en: "Copy direct link to this playlist", es: "Copiar enlace directo a esta playlist", de: "Direktlink zu dieser Playlist kopieren" },
    "Créer un lien invité temporaire (sans compte)": { en: "Create temporary guest link (no account needed)", es: "Crear enlace temporal de invitado (sin cuenta)", de: "Temporären Gast-Link erstellen (ohne Konto)" },
    "Mettre cette playlist en cache pour l'écoute hors-ligne": { en: "Cache this playlist for offline listening", es: "Guardar esta playlist en caché para escuchar sin conexión", de: "Diese Playlist für Offline-Wiedergabe speichern" },
    "Créer similaire": { en: "Create similar", es: "Crear similar", de: "Ähnliche erstellen" },
    "Renommer": { en: "Rename", es: "Renombrar", de: "Umbenennen" },
    "🌐 Rendre publique": { en: "🌐 Make public", es: "🌐 Hacer pública", de: "🌐 Öffentlich machen" },
    "🔒 Rendre privée": { en: "🔒 Make private", es: "🔒 Hacer privada", de: "🔒 Privat machen" },
    "🤝 Désactiver collaboratif": { en: "🤝 Disable collaborative", es: "🤝 Desactivar colaborativa", de: "🤝 Kollaborativ deaktivieren" },
    "🤝 Rendre collaborative": { en: "🤝 Make collaborative", es: "🤝 Hacer colaborativa", de: "🤝 Kollaborativ machen" },
    "Supprimer": { en: "Delete", es: "Eliminar", de: "Löschen" },
    "Courbe de progression (Énergie & BPM)": { en: "Flow curve (Energy & BPM)", es: "Curva de progresión (Energía y BPM)", de: "Verlaufskurve (Energie & BPM)" },
    "Profil vs bibliothèque": { en: "Profile vs library", es: "Perfil vs biblioteca", de: "Profil vs. Bibliothek" },
    "Aucun titre encore analysé audio dans cette playlist.": { en: "No audio-analyzed tracks in this playlist yet.", es: "Aún no hay pistas analizadas en esta playlist.", de: "Noch keine audioanalysierten Titel in dieser Playlist." },
    "Playlist supprimée.": { en: "Playlist deleted.", es: "Playlist eliminada.", de: "Playlist gelöscht." },
    "Playlist passée en mode collaboratif (publique) 🤝.": { en: "Playlist is now collaborative (public) 🤝.", es: "Playlist ahora es colaborativa (pública) 🤝.", de: "Playlist ist jetzt kollaborativ (öffentlich) 🤝." },
    "Mode collaboratif désactivé.": { en: "Collaborative mode disabled.", es: "Modo colaborativo desactivado.", de: "Kollaborativer Modus deaktiviert." },
    "Nouveau nom pour la playlist :": { en: "New name for the playlist:", es: "Nuevo nombre para la playlist:", de: "Neuer Name für die Playlist:" },
    "Piste retirée de la playlist.": { en: "Track removed from playlist.", es: "Pista eliminada de la playlist.", de: "Titel aus Playlist entfernt." },
    "Aucune playlist modifiable. Créez-en une ci-dessous :": { en: "No editable playlist. Create one below:", es: "Sin playlists editables. Crea una abajo:", de: "Keine bearbeitbare Playlist. Erstelle unten eine:" },
    "Ou créer une nouvelle playlist :": { en: "Or create a new playlist:", es: "O crear una nueva playlist:", de: "Oder neue Playlist erstellen:" },
    "Nom de la playlist…": { en: "Playlist name…", es: "Nombre de la playlist…", de: "Name der Playlist…" },
    "Créer & ajouter": { en: "Create & add", es: "Crear y añadir", de: "Erstellen & hinzufügen" },

    // Generator & Moods
    "Créer une playlist intelligente": { en: "Create a smart playlist", es: "Crear una playlist inteligente", de: "Intelligente Playlist erstellen" },
    "Mode de génération": { en: "Generation mode", es: "Modo de generación", de: "Erstellungsmodus" },
    "Ambiance prédéfinie": { en: "Preset mood", es: "Ambiente predefinido", de: "Voreingestellte Stimmung" },
    "Mode Radio (similarité acoustique)": { en: "Radio mode (acoustic similarity)", es: "Modo Radio (similitud acústica)", de: "Radio-Modus (akustische Ähnlichkeit)" },
    "Sur-mesure (filtres fins)": { en: "Custom (fine filters)", es: "A medida (filtros finos)", de: "Benutzerdefiniert (Feinfilter)" },
    "Voyage musical (Trajet A → B)": { en: "Musical Journey (Path A → B)", es: "Viaje musical (Ruta A → B)", de: "Musikalische Reise (Weg A → B)" },
    "Ambiance": { en: "Mood", es: "Ambiente", de: "Stimmung" },
    "Calme / Détente": { en: "Chill / Relax", es: "Calma / Relax", de: "Ruhig / Entspannung" },
    "Énergique / Dynamique / Sport": { en: "Energetic / Dynamic / Workout", es: "Enérgico / Dinámico / Deporte", de: "Energetisch / Dynamisch / Sport" },
    "Focus / Travail": { en: "Focus / Work", es: "Enfoque / Trabajo", de: "Fokus / Arbeit" },
    "Soirée / Groovy / Dansant": { en: "Party / Groovy / Dance", es: "Fiesta / Groovy / Baile", de: "Party / Groovy / Tanzbar" },
    "Nocturne / Mélancolique": { en: "Nocturnal / Melancholic", es: "Nocturno / Melancólico", de: "Nächtlich / Melancholisch" },
    "Réveil en douceur (progressif)": { en: "Gentle Wake-up (progressive)", es: "Despertar suave (progresivo)", de: "Sanftes Aufwachen (progressiv)" },
    "Acoustique / Organique": { en: "Acoustic / Organic", es: "Acústico / Orgánico", de: "Akustisch / Organisch" },
    "Référence Radio": { en: "Radio seed", es: "Referencia de Radio", de: "Radio-Quelle" },
    "Toutes mes playlists enregistrées": { en: "All my saved playlists", es: "Todas mis playlists guardadas", de: "Alle meine gespeicherten Playlists" },
    "Une playlist précise": { en: "A specific playlist", es: "Una playlist específica", de: "Eine bestimmte Playlist" },
    "Un artiste": { en: "An artist", es: "Un artista", de: "Ein Künstler" },
    "Un morceau": { en: "A track", es: "Una pista", de: "Ein Titel" },
    "Playlist source": { en: "Source playlist", es: "Playlist de origen", de: "Quell-Playlist" },
    "Artiste ou titre recherché": { en: "Artist or track query", es: "Artista o título buscado", de: "Gesuchter Künstler oder Titel" },
    "Objectif": { en: "Target", es: "Objetivo", de: "Ziel" },
    "Durée (minutes)": { en: "Duration (minutes)", es: "Duración (minutos)", de: "Dauer (Minuten)" },
    "Nombre de titres": { en: "Number of tracks", es: "Número de pistas", de: "Anzahl Titel" },
    "Taille (Mo)": { en: "Size (MB)", es: "Tamaño (MB)", de: "Größe (MB)" },
    "Valeur cible": { en: "Target value", es: "Valor objetivo", de: "Zielwert" },
    "Max titres / artiste (0 = illimité)": { en: "Max tracks / artist (0 = unlimited)", es: "Máx pistas / artista (0 = ilimitado)", de: "Max. Titel / Künstler (0 = unbegrenzt)" },
    "Enchaînement": { en: "Track ordering", es: "Orden", de: "Reihenfolge" },
    "Fluide (BPM + énergie + harmonie Camelot)": { en: "Smooth flow (BPM + energy + Camelot harmony)", es: "Fluido (BPM + energía + armonía Camelot)", de: "Fließend (BPM + Energie + Camelot-Harmonie)" },
    "Montée en puissance": { en: "Ramp up (energy rise)", es: "Subida de intensidad", de: "Steigerung" },
    "Descente calme": { en: "Cool down (energy drop)", es: "Bajada tranquila", de: "Ruhiger Ausklang" },
    "Pertinence pure": { en: "Pure relevance", es: "Relevancia pura", de: "Reine Relevanz" },
    "Morceau de départ (A)": { en: "Start track (A)", es: "Pista inicial (A)", de: "Starttitel (A)" },
    "Rechercher le morceau A…": { en: "Search track A…", es: "Buscar pista A…", de: "Titel A suchen…" },
    "Morceau d'arrivée (B)": { en: "End track (B)", es: "Pista final (B)", de: "Zieltitel (B)" },
    "Rechercher le morceau B…": { en: "Search track B…", es: "Buscar pista B…", de: "Titel B suchen…" },
    "Nombre d'étapes (A → B)": { en: "Number of steps (A → B)", es: "Número de pasos (A → B)", de: "Anzahl Schritte (A → B)" },
    "Énergie min (0-1)": { en: "Min energy (0-1)", es: "Energía mín (0-1)", de: "Min. Energie (0–1)" },
    "Énergie max (0-1)": { en: "Max energy (0-1)", es: "Energía máx (0-1)", de: "Max. Energie (0–1)" },
    "Vocal min (0-1)": { en: "Min vocal (0-1)", es: "Vocal mín (0-1)", de: "Min. Gesang (0–1)" },
    "Vocal max (0-1)": { en: "Max vocal (0-1)", es: "Vocal máx (0-1)", de: "Max. Gesang (0–1)" },
    "Acoustique min (0-1)": { en: "Min acoustic (0-1)", es: "Acústica mín (0-1)", de: "Min. Akustik (0–1)" },
    "Mode tonal": { en: "Tonal mode", es: "Modo tonal", de: "Tonart-Modus" },
    "Tous": { en: "All", es: "Todos", de: "Alle" },
    "Genre(s) (optionnel, séparés par virgule)": { en: "Genre(s) (optional, comma-separated)", es: "Género(s) (opcional, separados por coma)", de: "Genre(s) (optional, kommagetrennt)" },
    "Année min": { en: "Min year", es: "Año mín", de: "Min. Jahr" },
    "Année max": { en: "Max year", es: "Año máx", de: "Max. Jahr" },
    "Exclure les titres déjà présents dans mes playlists enregistrées (idéal pour créer une compilation inédite)": { en: "Exclude tracks already in my saved playlists (great for fresh compilations)", es: "Excluir pistas ya presentes en mis playlists guardadas (ideal para recopilaciones inéditas)", de: "Titel aus meinen gespeicherten Playlists ausschließen (ideal für neue Zusammenstellungen)" },
    "Générer la playlist": { en: "Generate playlist", es: "Generar playlist", de: "Playlist generieren" },
    "Aucun titre ne correspond à ces critères.": { en: "No tracks match these criteria.", es: "Ninguna pista coincide con estos criterios.", de: "Keine Titel entsprechen diesen Kriterien." },
    "▶ Écouter l'aperçu": { en: "▶ Play preview", es: "▶ Escuchar vista previa", de: "▶ Vorschau abspielen" },
    "Publique": { en: "Public", es: "Pública", de: "Öffentlich" },
    "Enregistrer en base": { en: "Save to library", es: "Guardar en biblioteca", de: "Speichern" },
    "Nouvelle playlist": { en: "New playlist", es: "Nueva playlist", de: "Neue Playlist" },
    "Sélectionnez les morceaux A et B dans les suggestions.": { en: "Select tracks A and B from the suggestions.", es: "Selecciona las pistas A y B de las sugerencias.", de: "Wähle Titel A und B aus den Vorschlägen aus." },
    "Aucun titre analysé trouvé": { en: "No analyzed track found", es: "No se encontró ninguna pista analizada", de: "Kein analysierter Titel gefunden" },

    // Player bar, Queue, Lyrics, Sleep timer
    "Morceau précédent (Shift+←)": { en: "Previous track (Shift+←)", es: "Pista anterior (Shift+←)", de: "Vorheriger Titel (Shift+←)" },
    "Lecture / Pause (Espace)": { en: "Play / Pause (Space)", es: "Reproducir / Pausa (Espacio)", de: "Wiedergabe / Pause (Leertaste)" },
    "Morceau suivant (Shift+→)": { en: "Next track (Shift+→)", es: "Siguiente pista (Shift+→)", de: "Nächster Titel (Shift+→)" },
    "Lecture aléatoire dans la file": { en: "Shuffle queue", es: "Reproducción aleatoria", de: "Zufallswiedergabe" },
    "Radio infinie (Auto-DJ : enchaîne automatiquement des titres similaires)": { en: "Infinite Radio (Auto-DJ: automatically queues similar tracks)", es: "Radio infinita (Auto-DJ: encadena pistas similares automáticamente)", de: "Endlos-Radio (Auto-DJ: reiht automatisch ähnliche Titel an)" },
    "Ajouter / retirer des favoris": { en: "Add / remove favorite", es: "Añadir / quitar favorito", de: "Zu Favoriten hinzufügen / entfernen" },
    "Épingler ce morceau sur le Mur des pépites": { en: "Pin this track to the Gems Wall", es: "Fijar esta pista en el Muro de joyas", de: "Diesen Titel an die Perlenwand pinnen" },
    "Ajouter ce morceau à une playlist": { en: "Add this track to a playlist", es: "Añadir esta pista a una playlist", de: "Diesen Titel zu einer Playlist hinzufügen" },
    "Télécharger ce morceau (MP3)": { en: "Download this track (MP3)", es: "Descargar esta pista (MP3)", de: "Diesen Titel herunterladen (MP3)" },
    "Partager ce morceau (lien direct ou lien invité)": { en: "Share this track (direct or guest link)", es: "Compartir esta pista (enlace directo o de invitado)", de: "Diesen Titel teilen (Direkt- oder Gast-Link)" },
    "Diffuser mon écoute en direct (les autres peuvent rejoindre sans modifier)": { en: "Broadcast my listening live (others can listen along)", es: "Emitir mi escucha en directo (otros pueden unirse sin modificar)", de: "Meine Wiedergabe live streamen (andere können nur mithören)" },
    "Arrêter ma diffusion en direct (votre lecture continue)": { en: "Stop my live broadcast (your playback continues)", es: "Detener mi emisión en directo (tu reproducción continúa)", de: "Meinen Live-Stream stoppen (deine Wiedergabe läuft weiter)" },
    "Diffuser vers vos enceintes Amazon Echo (Alexa)": { en: "Cast to your Amazon Echo speakers (Alexa)", es: "Enviar a tus altavoces Amazon Echo (Alexa)", de: "Auf Amazon Echo-Lautsprecher übertragen (Alexa)" },
    "Afficher les paroles": { en: "Show lyrics", es: "Mostrar letra", de: "Liedtext anzeigen" },
    "Égaliseur graphique & normalisation du volume (LUFS)": { en: "Graphic equalizer & loudness normalization (LUFS)", es: "Ecualizador gráfico y normalización de volumen (LUFS)", de: "Grafik-Equalizer & Lautstärke-Normalisierung (LUFS)" },
    "Mode Plein Écran Soirée / TV (touche F)": { en: "Fullscreen Party / TV Mode (key F)", es: "Modo Pantalla Completa Fiesta / TV (tecla F)", de: "Vollbild Party-/TV-Modus (Taste F)" },
    "Afficher la file de lecture": { en: "Show playback queue", es: "Mostrar cola de reproducción", de: "Wiedergabeliste anzeigen" },
    "Fondu enchaîné & minuterie de sommeil": { en: "Crossfade & sleep timer", es: "Fundido encadenado y temporizador", de: "Überblendung & Sleep-Timer" },
    "Fondu enchaîné (Crossfade)": { en: "Crossfade", es: "Fundido encadenado (Crossfade)", de: "Überblendung (Crossfade)" },
    "Off": { en: "Off", es: "Off", de: "Aus" },
    "Minuterie de sommeil": { en: "Sleep timer", es: "Temporizador de apagado", de: "Sleep-Timer" },
    "Fin du titre": { en: "End of track", es: "Fin de pista", de: "Titelende" },
    "Trouver des morceaux acoustiquement similaires": { en: "Find acoustically similar tracks", es: "Buscar pistas acústicamente similares", de: "Akustisch ähnliche Titel finden" },
    "Fermer le lecteur": { en: "Close player", es: "Cerrar reproductor", de: "Player schließen" },
    "Paroles": { en: "Lyrics", es: "Letra", de: "Liedtext" },
    "Rechercher à nouveau": { en: "Search again", es: "Buscar de nuevo", de: "Erneut suchen" },
    "Fermer": { en: "Close", es: "Cerrar", de: "Schließen" },
    "Lancez un morceau pour afficher ses paroles.": { en: "Play a track to display its lyrics.", es: "Reproduce una pista para ver su letra.", de: "Spiele einen Titel ab, um den Liedtext zu sehen." },
    "Recherche des paroles…": { en: "Searching lyrics…", es: "Buscando letra…", de: "Suche Liedtext…" },
    "Aucune parole trouvée dans les tags MP3 ni sur LRCLIB pour ce titre.": { en: "No lyrics found in MP3 tags or on LRCLIB for this track.", es: "No se encontró letra en las etiquetas MP3 ni en LRCLIB para esta pista.", de: "Kein Liedtext in MP3-Tags oder auf LRCLIB für diesen Titel gefunden." },
    "Tags MP3 intégrés": { en: "Embedded MP3 tags", es: "Etiquetas MP3 integradas", de: "Eingebettete MP3-Tags" },
    "• synchronisées (cliquez une ligne pour sauter)": { en: "• synced (click a line to jump)", es: "• sincronizada (haz clic en una línea para saltar)", de: "• synchronisiert (Zeile anklicken zum Springen)" },
    "Glisser pour réordonner": { en: "Drag to reorder", es: "Arrastrar para reordenar", de: "Ziehen zum Sortieren" },
    "Monter": { en: "Move up", es: "Subir", de: "Nach oben" },
    "Descendre": { en: "Move down", es: "Bajar", de: "Nach unten" },
    "Retirer": { en: "Remove", es: "Quitar", de: "Entfernen" },
    "🔀 Mélanger la suite": { en: "🔀 Shuffle upcoming", es: "🔀 Mezclar siguientes", de: "🔀 Kommende mischen" },
    "Mélanger les prochains titres": { en: "Shuffle upcoming tracks", es: "Mezclar las próximas pistas", de: "Nächste Titel mischen" },
    "Nom de playlist…": { en: "Playlist name…", es: "Nombre de playlist…", de: "Playlist-Name…" },
    "Enregistrer en playlist": { en: "Save as playlist", es: "Guardar como playlist", de: "Als Playlist speichern" },
    "Vider": { en: "Clear", es: "Vaciar", de: "Leeren" },
    "Glissez-déposez les lignes (⠿) ou utilisez ↑/↓ pour réordonner la file.": { en: "Drag and drop rows (⠿) or use ↑/↓ to reorder the queue.", es: "Arrastra y suelta las filas (⠿) o usa ↑/↓ para reordenar la cola.", de: "Zeilen (⠿) ziehen oder ↑/↓ nutzen, um die Warteschlange zu ordnen." },
    "La file de lecture est vide.": { en: "The playback queue is empty.", es: "La cola de reproducción está vacía.", de: "Die Warteschlange ist leer." },
    "File vide": { en: "Empty queue", es: "Cola vacía", de: "Leere Warteschlange" },
    "La file est vide.": { en: "The queue is empty.", es: "La cola está vacía.", de: "Die Warteschlange ist leer." },
    "Titres à venir mélangés.": { en: "Upcoming tracks shuffled.", es: "Próximas pistas mezcladas.", de: "Kommende Titel gemischt." },
    "Indiquez un nom de playlist.": { en: "Please enter a playlist name.", es: "Indica un nombre de playlist.", de: "Bitte gib einen Playlist-Namen ein." },
    "Lecture aléatoire activée.": { en: "Shuffle enabled.", es: "Reproducción aleatoria activada.", de: "Zufallswiedergabe aktiviert." },
    "Lecture aléatoire désactivée.": { en: "Shuffle disabled.", es: "Reproducción aleatoria desactivada.", de: "Zufallswiedergabe deaktiviert." },
    "∞ Radio infinie (Auto-DJ) activée.": { en: "∞ Infinite Radio (Auto-DJ) enabled.", es: "∞ Radio infinita (Auto-DJ) activada.", de: "∞ Endlos-Radio (Auto-DJ) aktiviert." },
    "Radio infinie désactivée.": { en: "Infinite Radio disabled.", es: "Radio infinita desactivada.", de: "Endlos-Radio deaktiviert." },
    "🌙 fin": { en: "🌙 end", es: "🌙 fin", de: "🌙 Ende" },
    "Arrêt prévu à la fin du morceau en cours.": { en: "Scheduled to stop after current track.", es: "Parada programada al final de la pista actual.", de: "Stopp nach aktuellem Titel geplant." },
    "Minuterie désactivée.": { en: "Sleep timer disabled.", es: "Temporizador desactivado.", de: "Sleep-Timer deaktiviert." },
    "🌙 Arrêt programmé à la fin du morceau.": { en: "🌙 Stop scheduled at end of track.", es: "🌙 Parada programada al final de la pista.", de: "🌙 Stopp am Titelende programmiert." },
    "🌙 Minuterie de sommeil : lecture arrêtée à la fin du titre.": { en: "🌙 Sleep timer: playback stopped at end of track.", es: "🌙 Temporizador: reproducción detenida al final de la pista.", de: "🌙 Sleep-Timer: Wiedergabe am Titelende gestoppt." },
    "🌙 Minuterie de sommeil terminée — bonne nuit !": { en: "🌙 Sleep timer finished — good night!", es: "🌙 Temporizador finalizado — ¡buenas noches!", de: "🌙 Sleep-Timer abgelaufen — gute Nacht!" },
    "Fondu enchaîné désactivé.": { en: "Crossfade disabled.", es: "Fundido encadenado desactivado.", de: "Überblendung deaktiviert." },
    "Aucun morceau en lecture": { en: "No track playing", es: "Ninguna pista en reproducción", de: "Kein Titel wird abgespielt" },

    // Party Mode
    "Plein écran navigateur": { en: "Browser fullscreen", es: "Pantalla completa del navegador", de: "Browser-Vollbild" },
    "⛶ Plein écran": { en: "⛶ Fullscreen", es: "⛶ Pantalla completa", de: "⛶ Vollbild" },
    "Quitter le mode Soirée (Échap)": { en: "Exit Party Mode (Esc)", es: "Salir del modo Fiesta (Esc)", de: "Party-Modus beenden (Esc)" },
    "✕ Fermer": { en: "✕ Close", es: "✕ Cerrar", de: "✕ Schließen" },
    "Lancez d'abord un morceau pour ouvrir le mode Soirée.": { en: "Play a track first to open Party Mode.", es: "Reproduce primero una pista para abrir el modo Fiesta.", de: "Spiele zuerst einen Titel ab, um den Party-Modus zu öffnen." },

    // Listening Rooms
    "📻 Écoute commune": { en: "📻 Group Listening", es: "📻 Escucha compartida", de: "📻 Gemeinsam hören" },
    "Salons synchronisés & diffusion en direct": { en: "Synced rooms & live broadcast", es: "Salas sincronizadas y emisión en directo", de: "Synchrone Räume & Live-Stream" },
    "Actualiser les salons": { en: "Refresh rooms", es: "Actualizar salas", de: "Räume aktualisieren" },
    "Fermer le panneau": { en: "Close panel", es: "Cerrar panel", de: "Seitenleiste schließen" },
    "Salon quitté — reprise de votre lecture personnelle.": { en: "Left room — resumed personal playback.", es: "Saliste de la sala — reanudada tu escucha personal.", de: "Raum verlassen — persönliche Wiedergabe fortgesetzt." },
    "Ce salon est en diffusion seule : seul l'hôte peut modifier la file.": { en: "Broadcast-only room: only the host can edit the queue.", es: "Sala de solo emisión: solo el anfitrión puede modificar la cola.", de: "Nur-Senden-Raum: Nur der Host kann die Warteschlange ändern." },
    "Seul l'hôte peut réordonner la file de ce salon.": { en: "Only the host can reorder this room's queue.", es: "Solo el anfitrión puede reordenar la cola de esta sala.", de: "Nur der Host kann die Warteschlange neu ordnen." },
    "Seul l'hôte peut vider la file de ce salon.": { en: "Only the host can clear this room's queue.", es: "Solo el anfitrión puede vaciar la cola de esta sala.", de: "Nur der Host kann die Warteschlange leeren." },
    "Piloté par l'hôte du salon.": { en: "Controlled by the room host.", es: "Controlado por el anfitrión de la sala.", de: "Vom Raum-Host gesteuert." },
    "Seul l'hôte peut retirer des titres de ce salon.": { en: "Only the host can remove tracks from this room.", es: "Solo el anfitrión puede quitar pistas de esta sala.", de: "Nur der Host kann Titel aus diesem Raum entfernen." },
    "Lecture synchronisée avec le salon.": { en: "Playback synced with room.", es: "Reproducción sincronizada con la sala.", de: "Wiedergabe mit dem Raum synchronisiert." },
    "🔇 Son en attente — cliquez pour écouter en synchro": { en: "🔇 Audio waiting — click to listen in sync", es: "🔇 Audio en espera — haz clic para escuchar sincronizado", de: "🔇 Ton wartet — klicken zum synchronen Hören" },
    "🔊 Synchroniser": { en: "🔊 Sync", es: "🔊 Sincronizar", de: "🔊 Synchronisieren" },
    "📡 Diffusion en direct (votre lecteur pilote)": { en: "📡 Live broadcast (your player controls)", es: "📡 Emisión en directo (tu reproductor controla)", de: "📡 Live-Stream (dein Player steuert)" },
    "Aucun message pour le moment. Dites bonjour ou envoyez une réaction !": { en: "No messages yet. Say hi or send a reaction!", es: "Sin mensajes todavía. ¡Saluda o envía una reacción!", de: "Noch keine Nachrichten. Sag Hallo oder sende eine Reaktion!" },
    "Aucun morceau en cours": { en: "No track playing", es: "Ninguna pista en reproducción", de: "Kein Titel aktiv" },
    "Aucun salon actif pour le moment.": { en: "No active rooms right now.", es: "No hay salas activas en este momento.", de: "Derzeit keine aktiven Räume." },
    "📡 Mon écoute en direct (automatique)": { en: "📡 My live broadcast (automatic)", es: "📡 Mi emisión en directo (automática)", de: "📡 Mein Live-Stream (automatisch)" },
    "Créer un salon d'écoute": { en: "Create a listening room", es: "Crear una sala de escucha", de: "Hörraum erstellen" },
    "Nom du salon": { en: "Room name", es: "Nombre de la sala", de: "Raumname" },
    "ex. Soirée salon, Pause café…": { en: "e.g. Lounge Night, Coffee Break…", es: "ej. Noche chill, Pausa café…", de: "z. B. Abendrunde, Kaffeepause…" },
    "Droits des participants": { en: "Participant permissions", es: "Permisos de los participantes", de: "Teilnehmerrechte" },
    "📡 Diffusion seule — seul moi contrôle tout": { en: "📡 Broadcast only — only I control everything", es: "📡 Solo emisión — solo yo controlo todo", de: "📡 Nur Senden — nur ich steuere alles" },
    "🎧 Mode DJ + Jukebox — je contrôle, les autres ajoutent": { en: "🎧 DJ + Jukebox — I control, others can add", es: "🎧 Modo DJ + Jukebox — yo controlo, otros añaden", de: "🎧 DJ + Jukebox — ich steuere, andere fügen hinzu" },
    "🤝 Collaboratif ouvert — tout le monde contrôle": { en: "🤝 Open collaborative — everyone controls", es: "🤝 Colaborativo abierto — todos controlan", de: "🤝 Offen kollaborativ — alle steuern" },
    "📻 Créer le salon": { en: "📻 Create room", es: "📻 Crear sala", de: "📻 Raum erstellen" },
    "⏹ Arrêter ma diffusion": { en: "⏹ Stop broadcast", es: "⏹ Detener emisión", de: "⏹ Stream stoppen" },
    "Quitter": { en: "Leave", es: "Salir", de: "Verlassen" },
    "Mode :": { en: "Mode:", es: "Modo:", de: "Modus:" },
    "📡 Diffusion seule (lecture seule)": { en: "📡 Broadcast only (read-only)", es: "📡 Solo emisión (solo lectura)", de: "📡 Nur Senden (schreibgeschützt)" },
    "🎧 DJ + Jukebox (ajouts autorisés)": { en: "🎧 DJ + Jukebox (queue additions allowed)", es: "🎧 DJ + Jukebox (se permite añadir)", de: "🎧 DJ + Jukebox (Hinzufügen erlaubt)" },
    "🤝 Collaboratif ouvert": { en: "🤝 Open collaborative", es: "🤝 Colaborativo abierto", de: "🤝 Offen kollaborativ" },
    "📡 En direct (lecture seule)": { en: "📡 Live (read-only)", es: "📡 En directo (solo lectura)", de: "📡 Live (nur hören)" },
    "📡 Diffusion seule": { en: "📡 Broadcast only", es: "📡 Solo emisión", de: "📡 Nur Senden" },
    "🎧 DJ + Jukebox": { en: "🎧 DJ + Jukebox", es: "🎧 DJ + Jukebox", de: "🎧 DJ + Jukebox" },
    "🤝 Collaboratif": { en: "🤝 Collaborative", es: "🤝 Colaborativo", de: "🤝 Kollaborativ" },
    "⟳ Recaler": { en: "⟳ Resync", es: "⟳ Resincronizar", de: "⟳ Neu syncen" },
    "Recaler sur l'hôte": { en: "Resync with host", es: "Resincronizar con el anfitrión", de: "Mit Host synchronisieren" },
    "Auditeurs connectés": { en: "Connected listeners", es: "Oyentes conectados", de: "Verbundene Zuhörer" },
    "💬 Chat": { en: "💬 Chat", es: "💬 Chat", de: "💬 Chat" },
    "Écrire un message au salon…": { en: "Write a message to the room…", es: "Escribe un mensaje a la sala…", de: "Nachricht an den Raum schreiben…" },
    "Envoyer": { en: "Send", es: "Enviar", de: "Senden" },
    "Lancer ce titre": { en: "Play this track", es: "Reproducir esta pista", de: "Diesen Titel starten" },
    "Copier le lien du salon": { en: "Copy room link", es: "Copiar enlace de la sala", de: "Raum-Link kopieren" },
    "Copier le lien d'invitation": { en: "Copy invite link", es: "Copiar enlace de invitación", de: "Einladungslink kopieren" },
    "Lancer ou rejoindre un Blind Test dans ce salon": { en: "Start or join a Blind Test in this room", es: "Iniciar o unirse a un Blind Test en esta sala", de: "Blindtest in diesem Raum starten oder beitreten" },
    "Fermer le salon pour tous": { en: "Close room for everyone", es: "Cerrar sala para todos", de: "Raum für alle schließen" },
    "Précédent": { en: "Previous", es: "Anterior", de: "Zurück" },
    "Suivant": { en: "Next", es: "Siguiente", de: "Weiter" },
    "📡 Réactiver ma diffusion": { en: "📡 Resume my broadcast", es: "📡 Reactivar mi emisión", de: "📡 Meinen Stream fortsetzen" },
    "📡 Démarrer ma diffusion maintenant": { en: "📡 Start my broadcast now", es: "📡 Iniciar mi emisión ahora", de: "📡 Meinen Stream jetzt starten" },
    "📡 Diffusion en direct activée ! Les autres peuvent écouter sans rien modifier.": { en: "📡 Live broadcast enabled! Others can listen along.", es: "📡 ¡Emisión en directo activada! Otros pueden escuchar sin modificar.", de: "📡 Live-Stream aktiviert! Andere können nur mithören." },
    "📡 Diffusion en direct mise en pause pour cette session (cliquez sur 📡 pour la réactiver).": { en: "📡 Live broadcast paused for this session (click 📡 to resume).", es: "📡 Emisión en directo pausada para esta sesión (haz clic en 📡 para reactivar).", de: "📡 Live-Stream für diese Sitzung pausiert (auf 📡 klicken zum Fortsetzen)." },
    "Fermer définitivement ce salon pour tous les participants ?": { en: "Permanently close this room for all participants?", es: "¿Cerrar definitivamente esta sala para todos los participantes?", de: "Diesen Raum dauerhaft für alle Teilnehmer schließen?" },
    "Salon fermé.": { en: "Room closed.", es: "Sala cerrada.", de: "Raum geschlossen." },
    "Action refusée.": { en: "Action denied.", es: "Acción denegada.", de: "Aktion verweigert." },
    "Mode du salon mis à jour.": { en: "Room mode updated.", es: "Modo de sala actualizado.", de: "Raummodus aktualisiert." },
    "Lecture seule : seul l'hôte peut modifier la file de ce salon.": { en: "Read-only: only the host can edit this room's queue.", es: "Solo lectura: solo el anfitrión puede modificar la cola.", de: "Schreibgeschützt: Nur der Host kann die Warteschlange ändern." },

    // Account, Admin, Users, Scanner, Play logs
    "Changer mon mot de passe": { en: "Change my password", es: "Cambiar mi contraseña", de: "Mein Passwort ändern" },
    "Mot de passe actuel": { en: "Current password", es: "Contraseña actual", de: "Aktuelles Passwort" },
    "Nouveau mot de passe (min. 4 car.)": { en: "New password (min. 4 chars)", es: "Nueva contraseña (mín. 4 car.)", de: "Neues Passwort (min. 4 Zeichen)" },
    "Confirmer": { en: "Confirm", es: "Confirmar", de: "Bestätigen" },
    "Mettre à jour": { en: "Update", es: "Actualizar", de: "Aktualisieren" },
    "Les mots de passe ne correspondent pas.": { en: "Passwords do not match.", es: "Las contraseñas no coinciden.", de: "Passwörter stimmen nicht überein." },
    "Mot de passe mis à jour (Web & DSub).": { en: "Password updated (Web & DSub).", es: "Contraseña actualizada (Web y DSub).", de: "Passwort aktualisiert (Web & DSub)." },
    "Utilisateur": { en: "User", es: "Usuario", de: "Benutzer" },
    "Rôle": { en: "Role", es: "Rol", de: "Rolle" },
    "Statut": { en: "Status", es: "Estado", de: "Status" },
    "Dernière connexion": { en: "Last login", es: "Última conexión", de: "Letzte Anmeldung" },
    "Actions": { en: "Actions", es: "Acciones", de: "Aktionen" },
    "Actif": { en: "Active", es: "Activo", de: "Aktiv" },
    "Désactivé": { en: "Disabled", es: "Desactivado", de: "Deaktiviert" },
    "Suppr.": { en: "Del.", es: "Elim.", de: "Lösch." },
    "Ajouter un utilisateur (Web + DSub)": { en: "Add user (Web + DSub)", es: "Añadir usuario (Web + DSub)", de: "Benutzer hinzufügen (Web + DSub)" },
    "Identifiant": { en: "Username", es: "Usuario", de: "Benutzername" },
    "Nom affiché (opt.)": { en: "Display name (opt.)", es: "Nombre visible (opc.)", de: "Anzeigename (opt.)" },
    "Créer": { en: "Create", es: "Crear", de: "Erstellen" },
    "Utilisateur créé.": { en: "User created.", es: "Usuario creado.", de: "Benutzer erstellt." },
    "MP3 détectés sur disque": { en: "MP3s found on disk", es: "MP3 detectados en disco", de: "MP3s auf Festplatte erkannt" },
    "Scanner la bibliothèque": { en: "Scan library", es: "Escanear biblioteca", de: "Bibliothek scannen" },
    "⟳ Scan rapide (tags & suppressions)": { en: "⟳ Quick scan (tags & removals)", es: "⟳ Escaneo rápido (etiquetas y borrados)", de: "⟳ Schnellscan (Tags & Löschungen)" },
    "Scan complet (+ analyse audio)": { en: "Full scan (+ audio analysis)", es: "Escaneo completo (+ análisis audio)", de: "Vollscan (+ Audioanalyse)" },
    "⟳ Scanner": { en: "⟳ Scan", es: "⟳ Escanear", de: "⟳ Scannen" },
    "Prêt": { en: "Ready", es: "Listo", de: "Bereit" },
    "Erreur lors du scan": { en: "Scan error", es: "Error durante el escaneo", de: "Fehler beim Scannen" },
    "Qui a écouté quoi": { en: "Who listened to what", es: "Quién escuchó qué", de: "Wer hat was gehört" },
    "Filtrer artiste, titre, album, client…": { en: "Filter artist, title, album, client…", es: "Filtrar artista, título, álbum, cliente…", de: "Künstler, Titel, Album, Client filtern…" },
    "Tous les utilisateurs": { en: "All users", es: "Todos los usuarios", de: "Alle Benutzer" },
    "↻ Actualiser": { en: "↻ Refresh", es: "↻ Actualizar", de: "↻ Aktualisieren" },
    "Aucune écoute enregistrée pour ce filtre.": { en: "No plays recorded for this filter.", es: "Ninguna reproducción registrada para este filtro.", de: "Keine Wiedergaben für diesen Filter gefunden." },
    "Date": { en: "Date", es: "Fecha", de: "Datum" },
    "Source": { en: "Source", es: "Fuente", de: "Quelle" },

    // Stats / Wrapped
    "Mon Wrapped": { en: "My Wrapped", es: "Mi Resumen", de: "Mein Jahresrückblick" },
    "Cette année": { en: "This year", es: "Este año", de: "Dieses Jahr" },
    "Depuis toujours": { en: "All time", es: "Desde siempre", de: "Gesamtzeit" },
    "Mes stats": { en: "My stats", es: "Mis estadísticas", de: "Meine Statistiken" },
    "Copier le lien vers Mes stats": { en: "Copy link to My Stats", es: "Copiar enlace a Mis estadísticas", de: "Link zu Meinen Statistiken kopieren" },
    "Calcul de votre rétrospective d'écoute…": { en: "Computing your listening retrospective…", es: "Calculando tu retrospectiva de escucha…", de: "Berechne deinen Hör-Rückblick…" },
    "Aucune écoute enregistrée sur cette période. Lancez quelques morceaux pour voir votre profil musical !": { en: "No plays recorded in this period. Play a few tracks to see your musical profile!", es: "Ninguna reproducción en este período. ¡Escucha algunas pistas para ver tu perfil musical!", de: "Keine Wiedergaben in diesem Zeitraum. Spiele ein paar Titel ab, um dein Profil zu sehen!" },
    "écoutes": { en: "plays", es: "reproducciones", de: "Wiedergaben" },
    "Écoutes": { en: "Plays", es: "Reproducciones", de: "Wiedergaben" },
    "Tempo moyen": { en: "Average tempo", es: "Tempo medio", de: "Ø Tempo" },
    "▶ Lire mon Top titres": { en: "▶ Play my Top tracks", es: "▶ Reproducir mis Top pistas", de: "▶ Meine Top-Titel abspielen" },
    "Temps d'écoute": { en: "Listening time", es: "Tiempo de escucha", de: "Hörzeit" },
    "Titres uniques": { en: "Unique tracks", es: "Pistas únicas", de: "Einzigartige Titel" },
    "morceaux différents": { en: "different tracks", es: "pistas diferentes", de: "verschiedene Titel" },
    "Artistes uniques": { en: "Unique artists", es: "Artistas únicos", de: "Einzigartige Künstler" },
    "univers explorés": { en: "worlds explored", es: "universos explorados", de: "entdeckte Welten" },
    "Profil acoustique personnel": { en: "Personal acoustic profile", es: "Perfil acústico personal", de: "Persönliches Akustikprofil" },
    "Heures d'écoute (0h – 23h)": { en: "Listening hours (0h – 23h)", es: "Horas de escucha (0h – 23h)", de: "Hörzeiten (0–23 Uhr)" },
    "Genres les plus écoutés": { en: "Most listened genres", es: "Géneros más escuchados", de: "Meistgehörte Genres" },
    "Top Artistes": { en: "Top Artists", es: "Top Artistas", de: "Top-Künstler" },
    "Top Albums": { en: "Top Albums", es: "Top Álbumes", de: "Top-Alben" },
    "Top Titres": { en: "Top Tracks", es: "Top Pistas", de: "Top-Titel" },
    "Pas assez de titres analysés pour tracer le radar.": { en: "Not enough analyzed tracks to draw the radar.", es: "No hay suficientes pistas analizadas para dibujar el radar.", de: "Nicht genügend analysierte Titel für das Radar." },
    "Bibliothèque locale": { en: "Local library", es: "Biblioteca local", de: "Lokale Bibliothek" },

    // Smart Playlists Modal
    "Modifier la playlist dynamique ⚡": { en: "Edit smart playlist ⚡", es: "Editar playlist dinámica ⚡", de: "Dynamische Playlist bearbeiten ⚡" },
    "Nouvelle playlist dynamique ⚡": { en: "New smart playlist ⚡", es: "Nueva playlist dinámica ⚡", de: "Neue dynamische Playlist ⚡" },
    "Modèles :": { en: "Templates:", es: "Plantillas:", de: "Vorlagen:" },
    "♥ Favoris énergiques": { en: "♥ Energetic favorites", es: "♥ Favoritos enérgicos", de: "♥ Energetische Favoriten" },
    "🌙 Calme du soir": { en: "🌙 Evening chill", es: "🌙 Calma nocturna", de: "🌙 Ruhiger Abend" },
    "🧭 Jamais écoutés": { en: "🧭 Never played", es: "🧭 Nunca escuchados", de: "🧭 Nie gehört" },
    "🆕 Ajouts récents (30j)": { en: "🆕 Recent additions (30d)", es: "🆕 Recientes (30d)", de: "🆕 Neuzugänge (30T)" },
    "Nom de la playlist": { en: "Playlist name", es: "Nombre de la playlist", de: "Playlist-Name" },
    "Toute la bibliothèque": { en: "Entire library", es: "Toda la biblioteca", de: "Gesamte Bibliothek" },
    "Mes favoris ♥": { en: "My favorites ♥", es: "Mis favoritos ♥", de: "Meine Favoriten ♥" },
    "Jamais écoutés": { en: "Never played", es: "Nunca escuchados", de: "Nie gehört" },
    "Ajouts récents": { en: "Recent additions", es: "Añadidos recientemente", de: "Neuzugänge" },
    "Ambiance acoustique": { en: "Acoustic mood", es: "Ambiente acústico", de: "Akustische Stimmung" },
    "Ambiance (si source = Ambiance)": { en: "Mood (if source = Mood)", es: "Ambiente (si fuente = Ambiente)", de: "Stimmung (wenn Quelle = Stimmung)" },
    "Derniers X jours (si Ajouts récents)": { en: "Last X days (if Recent)", es: "Últimos X días (si Recientes)", de: "Letzte X Tage (bei Neuzugängen)" },
    "Genre(s) (optionnel, virgules)": { en: "Genre(s) (optional, commas)", es: "Género(s) (opcional, comas)", de: "Genre(s) (optional, Komma)" },
    "Fluide (acoustique + Camelot)": { en: "Smooth (acoustic + Camelot)", es: "Fluido (acústico + Camelot)", de: "Fließend (Akustik + Camelot)" },
    "Aléatoire": { en: "Random", es: "Aleatorio", de: "Zufällig" },
    "Plus récents d'abord": { en: "Newest first", es: "Más recientes primero", de: "Neueste zuerst" },
    "Max titres / artiste": { en: "Max tracks / artist", es: "Máx pistas / artista", de: "Max. Titel / Künstler" },
    "Playlist publique": { en: "Public playlist", es: "Playlist pública", de: "Öffentliche Playlist" },
    "Annuler": { en: "Cancel", es: "Cancelar", de: "Abbrechen" },
    "⚡ Enregistrer la playlist dynamique": { en: "⚡ Save smart playlist", es: "⚡ Guardar playlist dinámica", de: "⚡ Dynamische Playlist speichern" },

    // Library Audit
    "Analyse de la bibliothèque en cours (doublons, pistes manquantes, pochettes, tags)…": { en: "Auditing library (duplicates, missing tracks, covers, tags)…", es: "Analizando biblioteca (duplicados, pistas faltantes, portadas, etiquetas)…", de: "Bibliothek wird geprüft (Duplikate, fehlende Titel, Cover, Tags)…" },
    "Aucun doublon évident détecté !": { en: "No obvious duplicates detected!", es: "¡No se detectaron duplicados evidentes!", de: "Keine offensichtlichen Duplikate gefunden!" },
    "Présentes": { en: "Present", es: "Presentes", de: "Vorhanden" },
    "Pistes manquantes": { en: "Missing tracks", es: "Pistas faltantes", de: "Fehlende Titel" },
    "Ouvrir": { en: "Open", es: "Abrir", de: "Öffnen" },
    "Aucun album incomplet détecté !": { en: "No incomplete albums detected!", es: "¡No se detectaron álbumes incompletos!", de: "Keine unvollständigen Alben gefunden!" },
    "Tous les albums disposent d'une pochette !": { en: "All albums have a cover!", es: "¡Todos los álbumes tienen portada!", de: "Alle Alben haben ein Cover!" },
    "Sans artiste": { en: "Missing artist", es: "Sin artista", de: "Ohne Künstler" },
    "Sans album": { en: "Missing album", es: "Sin álbum", de: "Ohne Album" },
    "Sans année": { en: "Missing year", es: "Sin año", de: "Ohne Jahr" },
    "Sans genre": { en: "Missing genre", es: "Sin género", de: "Ohne Genre" },
    "Manquants": { en: "Missing", es: "Faltantes", de: "Fehlend" },
    "↻ Relancer": { en: "↻ Re-run", es: "↻ Relanzar", de: "↻ Neu starten" },
    "Tags incomplets": { en: "Incomplete tags", es: "Etiquetas incompletas", de: "Unvollständige Tags" },

    // EQ & LUFS
    "🎛️ Égaliseur & Volume (LUFS)": { en: "🎛️ Equalizer & Loudness (LUFS)", es: "🎛️ Ecualizador y Volumen (LUFS)", de: "🎛️ Equalizer & Lautstärke (LUFS)" },
    "⚖️ Normalisation automatique du volume (ReplayGain / LUFS)": { en: "⚖️ Auto loudness normalization (ReplayGain / LUFS)", es: "⚖️ Normalización automática de volumen (ReplayGain / LUFS)", de: "⚖️ Automatische Lautstärkenormalisierung (ReplayGain / LUFS)" },
    "Normalise automatiquement le volume à -16 LUFS grâce à vos analyses audio (sans modifier les MP3).": { en: "Automatically normalizes volume to -16 LUFS using your audio analyses (without modifying MP3 files).", es: "Normaliza automáticamente el volumen a -16 LUFS usando tus análisis de audio (sin modificar los MP3).", de: "Normalisiert die Lautstärke automatisch auf -16 LUFS anhand deiner Audioanalysen (ohne MP3s zu ändern)." },
    "Activer l'égaliseur 6 bandes": { en: "Enable 6-band equalizer", es: "Activar ecualizador de 6 bandas", de: "6-Band-Equalizer aktivieren" },
    "Neutre": { en: "Flat", es: "Plano", de: "Neutral" },
    "Nuit / Doux": { en: "Night / Soft", es: "Noche / Suave", de: "Nacht / Sanft" },

    // Surprise Album, Time Machine, Duo Mix, Gems Wall
    "Toutes les décennies": { en: "All decades", es: "Todas las décadas", de: "Alle Jahrzehnte" },
    "Jamais écouté": { en: "Never played", es: "Nunca escuchado", de: "Nie gehört" },
    "🎲 Tirer un album": { en: "🎲 Roll an album", es: "🎲 Sortear un álbum", de: "🎲 Album ziehen" },
    "Tirage en cours…": { en: "Rolling…", es: "Sorteando…", de: "Auswahl läuft…" },
    "▶ Écouter l'album": { en: "▶ Play album", es: "▶ Escuchar álbum", de: "▶ Album anhören" },
    "Ouvrir la fiche": { en: "Open album page", es: "Abrir ficha", de: "Album öffnen" },
    "🎲 Autre surprise": { en: "🎲 Another surprise", es: "🎲 Otra sorpresa", de: "🎲 Neue Überraschung" },
    "Voyage dans le temps…": { en: "Traveling through time…", es: "Viajando en el tiempo…", de: "Zeitreise läuft…" },
    "⏳ Vos souvenirs d'écoute": { en: "⏳ Your listening memories", es: "⏳ Tus recuerdos musicales", de: "⏳ Deine Hörerinnerungen" },
    "Explorez vos albums année par année :": { en: "Explore your albums year by year:", es: "Explora tus álbumes año por año:", de: "Entdecke deine Alben Jahr für Jahr:" },
    "Aucune année disponible": { en: "No years available", es: "Sin años disponibles", de: "Kein Jahr verfügbar" },
    "Aucun album pour cette année.": { en: "No albums for this year.", es: "Ningún álbum para este año.", de: "Keine Alben für dieses Jahr." },
    "Le Mix Duo compare deux comptes utilisateurs. Connectez-vous en mode multi-utilisateurs pour en profiter.": { en: "Duo Mix compares two user accounts. Sign in with multiple users enabled to use it.", es: "Mix Dúo compara dos cuentas de usuario. Inicia sesión en modo multiusuario para usarlo.", de: "Duo-Mix vergleicht zwei Benutzerkonten. Melde dich im Mehrbenutzermodus an." },
    "Chargement des profils musicaux…": { en: "Loading musical profiles…", es: "Cargando perfiles musicales…", de: "Musikprofile werden geladen…" },
    "Aucun autre utilisateur actif trouvé pour créer un Mix Duo.": { en: "No other active user found to create a Duo Mix.", es: "No se encontró otro usuario activo para crear un Mix Dúo.", de: "Kein anderer aktiver Benutzer für einen Duo-Mix gefunden." },
    "Comparer mes goûts avec :": { en: "Compare my tastes with:", es: "Comparar mis gustos con:", de: "Meinen Geschmack vergleichen mit:" },
    "▶ Écouter le Mix Duo": { en: "▶ Play Duo Mix", es: "▶ Escuchar Mix Dúo", de: "▶ Duo-Mix abspielen" },
    "💾 Enregistrer en playlist": { en: "💾 Save as playlist", es: "💾 Guardar como playlist", de: "💾 Als Playlist speichern" },
    "Profils acoustiques comparés": { en: "Compared acoustic profiles", es: "Perfiles acústicos comparados", de: "Verglichene Akustikprofile" },
    "Deux univers complémentaires à fusionner": { en: "Two complementary worlds to blend", es: "Dos universos complementarios por fusionar", de: "Zwei komplementäre Musikwelten zum Mischen" },
    "Pas encore d'artistes communs dans vos favoris/écoutes.": { en: "No shared artists in your favorites/plays yet.", es: "Aún no hay artistas comunes en vuestros favoritos/escuchas.", de: "Noch keine gemeinsamen Künstler in Favoriten/Wiedergaben." },
    "Nom de la playlist Mix Duo :": { en: "Duo Mix playlist name:", es: "Nombre de la playlist Mix Dúo:", de: "Name der Duo-Mix-Playlist:" },
    "Mur des pépites 📌": { en: "Gems Wall 📌", es: "Muro de joyas 📌", de: "Perlenwand 📌" },
    "📌 Partager une pépite": { en: "📌 Share a gem", es: "📌 Compartir una joya", de: "📌 Eine Perle teilen" },
    "Votre petit mot pour les autres (optionnel)": { en: "Your note for others (optional)", es: "Tu nota para los demás (opcional)", de: "Deine Notiz für andere (optional)" },
    "📌 Épingler sur le mur": { en: "📌 Pin to the wall", es: "📌 Fijar en el muro", de: "📌 An die Wand pinnen" },
    "📌 Pépite partagée sur le mur !": { en: "📌 Gem pinned to the wall!", es: "📌 ¡Joya fijada en el muro!", de: "📌 Perle an die Wand gepinnt!" },
    "Retirer cette pépite du mur ?": { en: "Remove this gem from the wall?", es: "¿Quitar esta joya del muro?", de: "Diese Perle von der Wand entfernen?" },
    "Aucune pépite épinglée pour le moment. Soyez le premier à partager un coup de cœur avec le bouton 📌 !": { en: "No gems pinned yet. Be the first to share a favorite with the 📌 button!", es: "Sin joyas fijadas aún. ¡Sé el primero en compartir una con el botón 📌!", de: "Noch keine Perlen angepinnt. Teile als Erster deinen Favoriten mit 📌!" },

    // Sharing & Offline PWA
    "🔗 Partager ce morceau": { en: "🔗 Share this track", es: "🔗 Compartir esta pista", de: "🔗 Diesen Titel teilen" },
    "🌐 Lien invité (sans compte)": { en: "🌐 Guest link (no account)", es: "🌐 Enlace invitado (sin cuenta)", de: "🌐 Gast-Link (ohne Konto)" },
    "Permet à n'importe qui d'écouter uniquement ce morceau dans le navigateur, sans compte zikPR.": { en: "Lets anyone play only this track in their browser, without a zikPR account.", es: "Permite a cualquiera escuchar solo esta pista en el navegador, sin cuenta zikPR.", de: "Ermöglicht jedem, nur diesen Titel im Browser ohne zikPR-Konto anzuhören." },
    "Expire dans 24 h": { en: "Expires in 24 h", es: "Caduca en 24 h", de: "Läuft in 24 Std. ab" },
    "Expire dans 7 jours": { en: "Expires in 7 days", es: "Caduca en 7 días", de: "Läuft in 7 Tagen ab" },
    "Expire dans 30 jours": { en: "Expires in 30 days", es: "Caduca en 30 días", de: "Läuft in 30 Tagen ab" },
    "Sans expiration": { en: "No expiration", es: "Sin caducidad", de: "Kein Ablaufdatum" },
    "🌐 Créer & copier le lien invité": { en: "🌐 Create & copy guest link", es: "🌐 Crear y copiar enlace invitado", de: "🌐 Gast-Link erstellen & kopieren" },
    "📋 Copier": { en: "📋 Copy", es: "📋 Copiar", de: "📋 Kopieren" },
    "🔗 Lien direct (membres zikPR)": { en: "🔗 Direct link (zikPR members)", es: "🔗 Enlace directo (miembros zikPR)", de: "🔗 Direktlink (zikPR-Mitglieder)" },
    "Ouvre directement ce morceau dans zikPR (nécessite un compte connecté).": { en: "Opens this track directly in zikPR (requires a signed-in account).", es: "Abre esta pista directamente en zikPR (requiere iniciar sesión).", de: "Öffnet diesen Titel direkt in zikPR (Anmeldung erforderlich)." },
    "🔗 Copier": { en: "🔗 Copy", es: "🔗 Copiar", de: "🔗 Kopieren" },
    "🌐 Lien invité copié dans le presse-papiers !": { en: "🌐 Guest link copied to clipboard!", es: "🌐 ¡Enlace invitado copiado al portapapeles!", de: "🌐 Gast-Link in die Zwischenablage kopiert!" },
    "🌐 Lien invité créé !": { en: "🌐 Guest link created!", es: "🌐 ¡Enlace invitado creado!", de: "🌐 Gast-Link erstellt!" },
    "🔗 Lien invité copié !": { en: "🔗 Guest link copied!", es: "🔗 ¡Enlace invitado copiado!", de: "🔗 Gast-Link kopiert!" },
    "Lien copié !": { en: "Link copied!", es: "¡Enlace copiado!", de: "Link kopiert!" },
    "Copiez ce lien :": { en: "Copy this link:", es: "Copia este enlace:", de: "Diesen Link kopieren:" },
    "Copiez ce lien invité :": { en: "Copy this guest link:", es: "Copia este enlace invitado:", de: "Diesen Gast-Link kopieren:" },
    "Chargement de vos liens partagés…": { en: "Loading your shared links…", es: "Cargando tus enlaces compartidos…", de: "Lade deine Freigabelinks…" },
    "Expiré": { en: "Expired", es: "Caducado", de: "Abgelaufen" },
    "Illimité": { en: "Unlimited", es: "Ilimitado", de: "Unbegrenzt" },
    "Révoquer": { en: "Revoke", es: "Revocar", de: "Widerrufen" },
    "Aucun lien invité actif. Utilisez le bouton « 🌐 Invité » ou « 🔗 » sur un morceau, un album ou une playlist.": { en: "No active guest links. Use the « 🌐 Guest » or « 🔗 » button on a track, album, or playlist.", es: "Sin enlaces invitados activos. Usa « 🌐 Invitado » o « 🔗 » en una pista, álbum o playlist.", de: "Keine aktiven Gast-Links. Nutze « 🌐 Gast-Link » oder « 🔗 » bei einem Titel, Album oder einer Playlist." },
    "Ces liens permettent d'écouter uniquement le morceau, l'album ou la playlist partagée, sans avoir besoin de compte.": { en: "These links let guests listen only to the shared track, album, or playlist without an account.", es: "Estos enlaces permiten escuchar solo la pista, álbum o playlist compartida sin cuenta.", de: "Mit diesen Links können Gäste nur den geteilten Titel, das Album oder die Playlist ohne Konto anhören." },
    "Contenu": { en: "Content", es: "Contenido", de: "Inhalt" },
    "Vues": { en: "Views", es: "Vistas", de: "Aufrufe" },
    "Expiration": { en: "Expiration", es: "Caducidad", de: "Ablauf" },
    "Révoquer ce lien invité ? Il cessera immédiatement de fonctionner.": { en: "Revoke this guest link? It will stop working immediately.", es: "¿Revocar este enlace invitado? Dejará de funcionar de inmediato.", de: "Diesen Gast-Link widerrufen? Er funktioniert sofort nicht mehr." },
    "Lien invité révoqué.": { en: "Guest link revoked.", es: "Enlace invitado revocado.", de: "Gast-Link widerrufen." },
    "Le cache hors-ligne nécessite un contexte HTTPS (PWA).": { en: "Offline caching requires HTTPS (PWA).", es: "La caché sin conexión requiere HTTPS (PWA).", de: "Offline-Cache erfordert HTTPS (PWA)." },
    "Aucun album ni playlist en cache hors-ligne sur cet appareil.": { en: "No albums or playlists cached offline on this device.", es: "Ningún álbum ni playlist en caché sin conexión en este dispositivo.", de: "Keine Alben oder Playlists offline auf diesem Gerät gespeichert." },
    "Retirer du cache": { en: "Remove from cache", es: "Quitar de caché", de: "Aus Cache entfernen" },

    // Blind Test
    "Source des morceaux": { en: "Track source", es: "Fuente de pistas", de: "Titelquelle" },
    "Une playlist": { en: "A playlist", es: "Una playlist", de: "Eine Playlist" },
    "Playlist": { en: "Playlist", es: "Playlist", de: "Playlist" },
    "Genre (optionnel)": { en: "Genre (optional)", es: "Género (opcional)", de: "Genre (optional)" },
    "Décennie (optionnel)": { en: "Decade (optional)", es: "Década (opcional)", de: "Jahrzehnt (optional)" },
    "Toutes": { en: "All", es: "Todas", de: "Alle" },
    "Nombre de manches": { en: "Number of rounds", es: "Número de rondas", de: "Anzahl Runden" },
    "5 manches": { en: "5 rounds", es: "5 rondas", de: "5 Runden" },
    "10 manches": { en: "10 rounds", es: "10 rondas", de: "10 Runden" },
    "15 manches": { en: "15 rounds", es: "15 rondas", de: "15 Runden" },
    "Durée par extrait": { en: "Clip duration", es: "Duración por clip", de: "Ausschnittdauer" },
    "20 secondes": { en: "20 seconds", es: "20 segundos", de: "20 Sekunden" },
    "25 secondes": { en: "25 seconds", es: "25 segundos", de: "25 Sekunden" },
    "35 secondes": { en: "35 seconds", es: "35 segundos", de: "35 Sekunden" },
    "🎯 Lancer le Blind Test": { en: "🎯 Start Blind Test", es: "🎯 Iniciar Blind Test", de: "🎯 Blindtest starten" },
    "🏆 Blind Test terminé !": { en: "🏆 Blind Test finished!", es: "🏆 ¡Blind Test terminado!", de: "🏆 Blindtest beendet!" },
    "Récapitulatif des morceaux :": { en: "Track recap:", es: "Resumen de pistas:", de: "Titelübersicht:" },
    "🎯 Rejouer": { en: "🎯 Play again", es: "🎯 Jugar de nuevo", de: "🎯 Nochmal spielen" },
    "🔊 Son": { en: "🔊 Audio", es: "🔊 Sonido", de: "🔊 Ton" },
    "Relancer le son": { en: "Restart audio", es: "Reiniciar sonido", de: "Ton neu starten" },
    "Écoutez et devinez l'artiste et le titre !": { en: "Listen and guess the artist and title!", es: "¡Escucha y adivina el artista y el título!", de: "Hör zu und rate Künstler und Titel!" },
    "Valider": { en: "Submit", es: "Enviar", de: "Absenden" },
    "👀 Révéler la réponse": { en: "👀 Reveal answer", es: "👀 Revelar respuesta", de: "👀 Antwort zeigen" },
    "Réponse": { en: "Answer", es: "Respuesta", de: "Antwort" },
    "En attente de la manche suivante…": { en: "Waiting for the next round…", es: "Esperando la siguiente ronda…", de: "Warte auf die nächste Runde…" },
    "Pas tout à fait, réessayez !": { en: "Not quite, try again!", es: "¡No del todo, inténtalo de nuevo!", de: "Nicht ganz, versuch es nochmal!" },
    "✓ Artiste trouvé": { en: "✓ Artist found", es: "✓ Artista acertado", de: "✓ Künstler erraten" },
    "? Artiste": { en: "? Artist", es: "? Artista", de: "? Künstler" },
    "✓ Titre trouvé": { en: "✓ Title found", es: "✓ Título acertado", de: "✓ Titel erraten" },
    "? Titre": { en: "? Title", es: "? Título", de: "? Titel" },
    "Manche suivante →": { en: "Next round →", es: "Siguiente ronda →", de: "Nächste Runde →" },
    "Voir le podium 🏆": { en: "View podium 🏆", es: "Ver podio 🏆", de: "Siegerpodest 🏆" },

    // Alexa Modal
    "Chargement de l'état Alexa…": { en: "Loading Alexa status…", es: "Cargando estado de Alexa…", de: "Alexa-Status wird geladen…" },
    "🔊 Diffuser vers Amazon Echo": { en: "🔊 Cast to Amazon Echo", es: "🔊 Enviar a Amazon Echo", de: "🔊 Auf Amazon Echo streamen" },
    "Sélection prête à envoyer": { en: "Selection ready to send", es: "Selección lista para enviar", de: "Auswahl bereit zum Senden" },
    "Uniquement le titre en cours": { en: "Current track only", es: "Solo la pista actual", de: "Nur aktueller Titel" },
    "Envoyer uniquement le morceau actuel": { en: "Send only the current track", es: "Enviar solo la pista actual", de: "Nur aktuellen Titel senden" },
    "Déjà lancée": { en: "Already played", es: "Ya reproducida", de: "Bereits gestartet" },
    "Prête à lancer": { en: "Ready to play", es: "Lista para reproducir", de: "Bereit zum Starten" },
    "Echo récents": { en: "Recent Echo devices", es: "Dispositivos Echo recientes", de: "Letzte Echo-Geräte" },
    "En veille": { en: "Idle", es: "En espera", de: "Inaktiv" },
    "Tester": { en: "Test", es: "Probar", de: "Testen" },
    "Tester ce webhook": { en: "Test this webhook", es: "Probar este webhook", de: "Diesen Webhook testen" },
    "Supprimer cette enceinte": { en: "Delete this speaker", es: "Eliminar este altavoz", de: "Diesen Lautsprecher löschen" },
    "Nom (ex. Echo Salon, Partout…)": { en: "Name (e.g. Living Room Echo, Everywhere…)", es: "Nombre (ej. Echo Salón, Todo…)", de: "Name (z. B. Echo Wohnzimmer, Überall…)" },
    "URL Webhook Voice Monkey ou Home Assistant (https://…)": { en: "Voice Monkey or Home Assistant webhook URL (https://…)", es: "URL Webhook Voice Monkey o Home Assistant (https://…)", de: "Voice Monkey oder Home Assistant Webhook-URL (https://…)" },
    "Corps JSON optionnel (pour POST Home Assistant, ex. {})": { en: "Optional JSON body (for Home Assistant POST, e.g. {})", es: "Cuerpo JSON opcional (para POST Home Assistant, ej. {})", de: "Optionaler JSON-Body (für Home Assistant POST, z. B. {})" },
    "+ Ajouter l'enceinte": { en: "+ Add speaker", es: "+ Añadir altavoz", de: "+ Lautsprecher hinzufügen" },
    "Enceinte Echo enregistrée !": { en: "Echo speaker saved!", es: "¡Altavoz Echo guardado!", de: "Echo-Lautsprecher gespeichert!" },
    "Sélection prête pour Alexa !": { en: "Selection ready for Alexa!", es: "¡Selección lista para Alexa!", de: "Auswahl bereit für Alexa!" },
    "Supprimer cette enceinte Echo ?": { en: "Delete this Echo speaker?", es: "¿Eliminar este altavoz Echo?", de: "Diesen Echo-Lautsprecher löschen?" },
    "Enceinte supprimée.": { en: "Speaker deleted.", es: "Altavoz eliminado.", de: "Lautsprecher gelöscht." },
    "📤 Préparer pour Alexa": { en: "📤 Stage for Alexa", es: "📤 Preparar para Alexa", de: "📤 Für Alexa vorbereiten" },
    "Sélection": { en: "Selection", es: "Selección", de: "Auswahl" },
    "Enceintes Echo (démarrage 1 clic sans parler)": { en: "Echo speakers (1-click voice-free start)", es: "Altavoces Echo (inicio en 1 clic sin hablar)", de: "Echo-Lautsprecher (1-Klick-Start ohne Sprache)" },
    "Jamais": { en: "Never", es: "Nunca", de: "Nie" },
    "Mise à jour automatique": { en: "Auto-updated", es: "Actualización automática", de: "Automatisch aktualisiert" },
    "Aucune enceinte configurée. Ajoutez un webhook": { en: "No speakers configured. Add a", es: "Ningún altavoz configurado. Añade un webhook", de: "Kein Lautsprecher konfiguriert. Füge unten einen" },
    "(gratuit) ou": { en: "(free) or", es: "(gratis) o", de: "(kostenlos) oder" },
    "ci-dessous pour démarrer vos Echo en 1 clic sans parler.": { en: "webhook below to start your Echo in 1 click without speaking.", es: "abajo para iniciar tus Echo en 1 clic sin hablar.", de: "Webhook hinzu, um Echo per 1-Klick ohne Sprache zu starten." },
    "Astuce Voice Monkey : créez un déclencheur → Routine Alexa avec action personnalisée": { en: "Voice Monkey tip: create a trigger → Alexa Routine with custom action", es: "Consejo Voice Monkey: crea un disparador → Rutina Alexa con acción personalizada", de: "Voice-Monkey-Tipp: Trigger erstellen → Alexa-Routine mit benutzerdefinierter Aktion" },
    "sur l'Echo choisi.": { en: "on the chosen Echo.", es: "en el Echo elegido.", de: "auf dem gewählten Echo." },
  };

  // Pattern rules for dynamic / interpolated strings
  const RULES = [
    // Queue & badges
    [/^File \((\d+)\)$/, { en: 'Queue ($1)', es: 'Cola ($1)', de: 'Warteschlange ($1)' }],
    [/^🎶 File \((\d+)\)$/, { en: '🎶 Queue ($1)', es: '🎶 Cola ($1)', de: '🎶 Warteschlange ($1)' }],
    [/^File de lecture \((\d+) titres — ([^—]+) — ([^)]+)\)$/, {
      en: 'Playback queue ($1 tracks — $2 — $3)',
      es: 'Cola de reproducción ($1 pistas — $2 — $3)',
      de: 'Warteschlange ($1 Titel — $2 — $3)',
    }],
    [/^Aperçu \((\d+) titres — ([^—]+) — ([^)]+)\)$/, {
      en: 'Preview ($1 tracks — $2 — $3)',
      es: 'Vista previa ($1 pistas — $2 — $3)',
      de: 'Vorschau ($1 Titel — $2 — $3)',
    }],
    [/^Moyenne : ([\d.]+) BPM • Énergie ([\d.]+)$/, {
      en: 'Average: $1 BPM • Energy $2',
      es: 'Media: $1 BPM • Energía $2',
      de: 'Ø $1 BPM • Energie $2',
    }],
    [/^il y a (\d+) min$/, { en: '$1 min ago', es: 'hace $1 min', de: 'vor $1 Min.' }],
    [/^Page (\d+) \/ (\d+)$/, { en: 'Page $1 / $2', es: 'Página $1 / $2', de: 'Seite $1 / $2' }],
    [/^([\d\s.,]+) titre\(s\) trouvé\(s\)$/, { en: '$1 track(s) found', es: '$1 pista(s) encontrada(s)', de: '$1 Titel gefunden' }],
    [/^([\d\s.,]+) albums — page (\d+)\/(\d+)$/, { en: '$1 albums — page $2/$3', es: '$1 álbumes — página $2/$3', de: '$1 Alben — Seite $2/$3' }],
    [/^([\d\s.,]+) artistes — page (\d+)\/(\d+)$/, { en: '$1 artists — page $2/$3', es: '$1 artistas — página $2/$3', de: '$1 Künstler — Seite $2/$3' }],
    [/^([\d\s.,]+) \/ ([\d\s.,]+) analysés \(([\d.]+)%\)$/, { en: '$1 / $2 analyzed ($3%)', es: '$1 / $2 analizados ($3%)', de: '$1 / $2 analysiert ($3%)' }],
    [/^([\d\s.,]+) points affichés \(sur ([\d\s.,]+) titres analysés\)\. Survolez pour inspecter, cliquez pour trouver les similaires\.$/, {
      en: '$1 points shown (out of $2 analyzed tracks). Hover to inspect, click to find similar tracks.',
      es: '$1 puntos mostrados (de $2 pistas analizadas). Pasa el cursor para inspeccionar, haz clic para ver similares.',
      de: '$1 Punkte angezeigt (von $2 analysierten Titeln). Überfahren zum Prüfen, klicken für ähnliche Titel.',
    }],

    // Now playing pill
    [/^(\d+) en écoute • (\d+) salons?$/, { en: '$1 listening • $2 room(s)', es: '$1 escuchando • $2 sala(s)', de: '$1 hören zu • $2 Raum/Räume' }],
    [/^(\d+) en écoute$/, { en: '$1 listening', es: '$1 escuchando', de: '$1 hören zu' }],
    [/^(\d+) salons?$/, { en: '$1 room(s)', es: '$1 sala(s)', de: '$1 Raum/Räume' }],
    [/^Écoute de (.+)$/, { en: '$1\'s stream', es: 'Escucha de $1', de: '$1s Stream' }],

    // Headings with counters
    [/^Gestion des utilisateurs \((\d+)\)$/, { en: 'User management ($1)', es: 'Gestión de usuarios ($1)', de: 'Benutzerverwaltung ($1)' }],
    [/^Journal des écoutes \(([\d\s.,]+)\)$/, { en: 'Play history ($1)', es: 'Historial de reproducción ($1)', de: 'Wiedergabeprotokoll ($1)' }],
    [/^Albums favoris \((\d+)\)$/, { en: 'Favorite albums ($1)', es: 'Álbumes favoritos ($1)', de: 'Lieblingsalben ($1)' }],
    [/^Titres favoris \((\d+)\)$/, { en: 'Favorite tracks ($1)', es: 'Pistas favoritas ($1)', de: 'Lieblingstitel ($1)' }],
    [/^Écoutés récemment \((\d+)\)$/, { en: 'Recently played ($1)', es: 'Escuchados recientemente ($1)', de: 'Zuletzt gehört ($1)' }],
    [/^🩺 Audit de la bibliothèque \(([\d\s.,]+) titres • ([\d\s.,]+) albums\)$/, {
      en: '🩺 Library audit ($1 tracks • $2 albums)',
      es: '🩺 Auditoría de biblioteca ($1 pistas • $2 álbumes)',
      de: '🩺 Bibliotheksprüfung ($1 Titel • $2 Alben)',
    }],
    [/^Doublons \((\d+)\)$/, { en: 'Duplicates ($1)', es: 'Duplicados ($1)', de: 'Duplikate ($1)' }],
    [/^Pistes manquantes \((\d+)\)$/, { en: 'Missing tracks ($1)', es: 'Pistas faltantes ($1)', de: 'Fehlende Titel ($1)' }],
    [/^Sans pochette \((\d+)\)$/, { en: 'Missing cover ($1)', es: 'Sin portada ($1)', de: 'Ohne Cover ($1)' }],
    [/^Albums de (\d+) \((\d+)\)$/, { en: 'Albums from $1 ($2)', es: 'Álbumes de $1 ($2)', de: 'Alben aus $1 ($2)' }],
    [/^Artistes en commun \((\d+)\)$/, { en: 'Shared artists ($1)', es: 'Artistas en común ($1)', de: 'Gemeinsame Künstler ($1)' }],
    [/^À découvrir chez (.+)$/, { en: 'To discover from $1', es: 'Por descubrir en $1', de: 'Zu entdecken bei $1' }],
    [/^Mix Duo \((\d+) titres enchaînés\)$/, { en: 'Duo Mix ($1 blended tracks)', es: 'Mix Dúo ($1 pistas enlazadas)', de: 'Duo-Mix ($1 gemischte Titel)' }],
    [/^Match musical : (.+) × (.+)$/, { en: 'Musical match: $1 × $2', es: 'Afinidad musical: $1 × $2', de: 'Musik-Match: $1 × $2' }],
    [/^(\d+)% compatible$/, { en: '$1% match', es: '$1% compatible', de: '$1% kompatibel' }],
    [/^(\d+) artiste\(s\) en commun$/, { en: '$1 shared artist(s)', es: '$1 artista(s) en común', de: '$1 gemeinsame(r) Künstler' }],
    [/^🔗 Liens de partage invités \((\d+)\)$/, { en: '🔗 Guest share links ($1)', es: '🔗 Enlaces de invitado ($1)', de: '🔗 Gast-Freigabelinks ($1)' }],
    [/^🎯 Blind Test — Manche (\d+) \/ (\d+)$/, { en: '🎯 Blind Test — Round $1 / $2', es: '🎯 Blind Test — Ronda $1 / $2', de: '🎯 Blindtest — Runde $1 / $2' }],
    [/^🎯 Blind Test musical \(Multijoueur salon\)$/, { en: '🎯 Music Blind Test (Room Multiplayer)', es: '🎯 Blind Test musical (Multijugador)', de: '🎯 Musik-Blindtest (Raum-Mehrspieler)' }],
    [/^Auditeurs connectés \((\d+)\)$/, { en: 'Connected listeners ($1)', es: 'Oyentes conectados ($1)', de: 'Verbundene Zuhörer ($1)' }],
    [/^Hôte : (.+) • (.+)$/, (m, lang) => {
      const mode = translateText(m[2], lang);
      return ({ en: `Host: ${m[1]} • ${mode}`, es: `Anfitrión: ${m[1]} • ${mode}`, de: `Host: ${m[1]} • ${mode}` })[lang];
    }],
    [/^Rétrospective de (.+)$/, { en: '$1\'s retrospective', es: 'Retrospectiva de $1', de: 'Rückblick von $1' }],
    [/^Titres similaires à « (.+) »$/, { en: 'Tracks similar to “$1”', es: 'Pistas similares a « $1 »', de: 'Ähnliche Titel zu „$1“' }],
    [/^(\d+) albums? • (\d+) titres?$/, { en: '$1 album(s) • $2 track(s)', es: '$1 álbum(es) • $2 pista(s)', de: '$1 Album/Alben • $2 Titel' }],
    [/^(\d+) titres?$/, { en: '$1 track(s)', es: '$1 pista(s)', de: '$1 Titel' }],
    [/^(\d+) titres? • ([^•]+) • ([^•]+)$/, { en: '$1 track(s) • $2 • $3', es: '$1 pista(s) • $2 • $3', de: '$1 Titel • $2 • $3' }],

    // Tooltips with dynamic names
    [/^Voir la fiche de (.+)$/, { en: 'View artist $1', es: 'Ver ficha de $1', de: 'Künstler $1 öffnen' }],
    [/^Ouvrir l'album (.+)$/, { en: 'Open album $1', es: 'Abrir álbum $1', de: 'Album $1 öffnen' }],
    [/^Dans : (.+)$/, { en: 'In: $1', es: 'En: $1', de: 'In: $1' }],
    [/^Déjà dans : (.+)$/, { en: 'Already in: $1', es: 'Ya en: $1', de: 'Bereits in: $1' }],
    [/^▶ Lancer sur (.+)$/, { en: '▶ Play on $1', es: '▶ Reproducir en $1', de: '▶ Auf $1 starten' }],
    [/^Charge la file et déclenche le webhook de (.+)$/, {
      en: 'Stages the queue and triggers $1\'s webhook',
      es: 'Carga la cola y activa el webhook de $1',
      de: 'Lädt die Warteschlange und löst den Webhook von $1 aus',
    }],
    [/^Extinction douce dans (.+)\.$/, { en: 'Soft fade-out in $1.', es: 'Apagado suave en $1.', de: 'Sanftes Ausblenden in $1.' }],
    [/^Envoyer (.+)$/, { en: 'Send $1', es: 'Enviar $1', de: '$1 senden' }],

    // Toasts, prompts, confirms
    [/^📻 Ajouté au salon : (.+)$/, { en: '📻 Added to room: $1', es: '📻 Añadido a la sala: $1', de: '📻 Zum Raum hinzugefügt: $1' }],
    [/^Lecture démarrée : (.+)$/, { en: 'Now playing: $1', es: 'Reproduciendo: $1', de: 'Wiedergabe gestartet: $1' }],
    [/^Ajouté à la file \(#(\d+)\) : (.+)$/, { en: 'Added to queue (#$1): $2', es: 'Añadido a la cola (#$1): $2', de: 'Zur Warteschlange (#$1) hinzugefügt: $2' }],
    [/^📻 Lire ensuite dans le salon : (.+)$/, { en: '📻 Playing next in room: $1', es: '📻 Siguiente en la sala: $1', de: '📻 Als Nächstes im Raum: $1' }],
    [/^Lire ensuite : (.+)$/, { en: 'Playing next: $1', es: 'Siguiente: $1', de: 'Als Nächstes: $1' }],
    [/^📻 (\d+) titre\(s\) ajouté\(s\) au salon(.*)\.$/, { en: '📻 $1 track(s) added to room$2.', es: '📻 $1 pista(s) añadida(s) a la sala$2.', de: '📻 $1 Titel zum Raum hinzugefügt$2.' }],
    [/^(\d+) titre\(s\) ajouté\(s\) juste après le morceau en cours(.*)\.$/, {
      en: '$1 track(s) queued right after current track$2.',
      es: '$1 pista(s) añadida(s) justo después de la pista actual$2.',
      de: '$1 Titel direkt nach dem aktuellen Titel eingereiht$2.',
    }],
    [/^File enregistrée en playlist « (.+) » \((\d+) titres\) !$/, {
      en: 'Queue saved as playlist “$1” ($2 tracks)!',
      es: '¡Cola guardada como playlist « $1 » ($2 pistas)!',
      de: 'Warteschlange als Playlist „$1“ ($2 Titel) gespeichert!',
    }],
    [/^∞ Radio infinie lancée autour de (.+)$/, { en: '∞ Infinite Radio started around $1', es: '∞ Radio infinita iniciada con $1', de: '∞ Endlos-Radio gestartet mit $1' }],
    [/^Impossible de lire « (.+) » \(fichier vide ou illisible\)\.$/, {
      en: 'Unable to play “$1” (empty or unreadable file).',
      es: 'No se puede reproducir « $1 » (archivo vacío o ilegible).',
      de: '„$1“ kann nicht abgespielt werden (leere oder unlesbare Datei).',
    }],
    [/^🌙 Minuterie réglée sur (\d+) minutes\.$/, { en: '🌙 Sleep timer set to $1 minutes.', es: '🌙 Temporizador ajustado a $1 minutos.', de: '🌙 Sleep-Timer auf $1 Minuten gestellt.' }],
    [/^Fondu enchaîné : (\d+) s\.$/, { en: 'Crossfade: $1 s.', es: 'Fundido encadenado: $1 s.', de: 'Überblendung: $1 s.' }],
    [/^Playlist renommée en « (.+) »\.$/, { en: 'Playlist renamed to “$1”.', es: 'Playlist renombrada a « $1 ».', de: 'Playlist umbenannt in „$1“.' }],
    [/^Playlist « (.+) » passée en (publique|privée)\.$/, (m, lang) => {
      const pub = m[2] === 'publique';
      return ({
        en: `Playlist “${m[1]}” is now ${pub ? 'public' : 'private'}.`,
        es: `Playlist « ${m[1]} » ahora es ${pub ? 'pública' : 'privada'}.`,
        de: `Playlist „${m[1]}“ ist jetzt ${pub ? 'öffentlich' : 'privat'}.`,
      })[lang];
    }],
    [/^Supprimer « (.+) » de la base SQLite \? \(Les fichiers MP3 ne sont pas touchés\.\)$/, {
      en: 'Delete “$1” from the database? (MP3 files are not touched.)',
      es: '¿Eliminar « $1 » de la base de datos? (Los archivos MP3 no se tocan.)',
      de: '„$1“ aus der Datenbank löschen? (MP3-Dateien bleiben unberührt.)',
    }],
    [/^Playlist « (.+) » supprimée\.$/, { en: 'Playlist “$1” deleted.', es: 'Playlist « $1 » eliminada.', de: 'Playlist „$1“ gelöscht.' }],
    [/^Playlist « (.+) » enregistrée \((\d+) titres\) !$/, {
      en: 'Playlist “$1” saved ($2 tracks)!',
      es: '¡Playlist « $1 » guardada ($2 pistas)!',
      de: 'Playlist „$1“ gespeichert ($2 Titel)!',
    }],
    [/^Playlist « (.+) » enregistrée !$/, { en: 'Playlist “$1” saved!', es: '¡Playlist « $1 » guardada!', de: 'Playlist „$1“ gespeichert!' }],
    [/^Playlist « (.+) » créée \((\d+) titre\(s\)\)\.$/, {
      en: 'Playlist “$1” created ($2 track(s)).',
      es: 'Playlist « $1 » creada ($2 pista(s)).',
      de: 'Playlist „$1“ erstellt ($2 Titel).',
    }],
    [/^Playlist dynamique « (.+) » enregistrée \((\d+) titres\) !$/, {
      en: 'Smart playlist “$1” saved ($2 tracks)!',
      es: '¡Playlist dinámica « $1 » guardada ($2 pistas)!',
      de: 'Dynamische Playlist „$1“ gespeichert ($2 Titel)!',
    }],
    [/^\+(\d+) titre\(s\) ajouté\(s\) à « (.+) » \((\d+) au total\)\.$/, {
      en: '+$1 track(s) added to “$2” ($3 total).',
      es: '+$1 pista(s) añadida(s) a « $2 » ($3 en total).',
      de: '+$1 Titel zu „$2“ hinzugefügt ($3 gesamt).',
    }],
    [/^Nouveau mot de passe pour (.+) \(min\. 4 caractères\) :$/, {
      en: 'New password for $1 (min. 4 characters):',
      es: 'Nueva contraseña para $1 (mín. 4 caracteres):',
      de: 'Neues Passwort für $1 (min. 4 Zeichen):',
    }],
    [/^Mot de passe de (.+) mis à jour\.$/, { en: 'Password updated for $1.', es: 'Contraseña de $1 actualizada.', de: 'Passwort für $1 aktualisiert.' }],
    [/^Rôle mis à jour \((.+)\)\.$/, { en: 'Role updated ($1).', es: 'Rol actualizado ($1).', de: 'Rolle aktualisiert ($1).' }],
    [/^Supprimer l'utilisateur « (.+) » ainsi que ses favoris et son historique \?$/, {
      en: 'Delete user “$1” along with their favorites and play history?',
      es: '¿Eliminar al usuario « $1 » junto con sus favoritos e historial?',
      de: 'Benutzer „$1“ samt Favoriten und Hörverlauf löschen?',
    }],
    [/^Utilisateur « (.+) » supprimé\.$/, { en: 'User “$1” deleted.', es: 'Usuario « $1 » eliminado.', de: 'Benutzer „$1“ gelöscht.' }],
    [/^Scan terminé : \+(\d+) maj, -(\d+) supprimé\(s\)\.$/, {
      en: 'Scan finished: +$1 updated, -$2 removed.',
      es: 'Escaneo terminado: +$1 act., -$2 eliminados.',
      de: 'Scan abgeschlossen: +$1 aktualisiert, -$2 entfernt.',
    }],
    [/^Lecture : (.+)$/, { en: 'Playing: $1', es: 'Reproduciendo: $1', de: 'Wiedergabe: $1' }],
    [/^Aucun titre disponible pour « (.+) »\.$/, { en: 'No tracks available for “$1”.', es: 'No hay pistas disponibles para « $1 ».', de: 'Keine Titel verfügbar für „$1“.' }],
    [/^🎧 À l'écoute avec (.+) : (.+)$/, { en: '🎧 Listening along with $1: $2', es: '🎧 Escuchando con $1: $2', de: '🎧 Hört mit $1: $2' }],
    [/^🔗 Lien copié \((.+)\) !$/, { en: '🔗 Link copied ($1)!', es: '¡🔗 Enlace copiado ($1)!', de: '🔗 Link kopiert ($1)!' }],
    [/^🔗 Lien copié !$/, { en: '🔗 Link copied!', es: '¡🔗 Enlace copiado!', de: '🔗 Link kopiert!' }],
    [/^📻 Salon « (.+) » créé !$/, { en: '📻 Room “$1” created!', es: '¡📻 Sala « $1 » creada!', de: '📻 Raum „$1“ erstellt!' }],
    [/^📻 Connecté au salon « (.+) »$/, { en: '📻 Connected to room “$1”', es: '📻 Conectado a la sala « $1 »', de: '📻 Mit Raum „$1“ verbunden' }],
    [/^Préréglage EQ : (.+)$/, (m, lang) => {
      const lbl = translateText(m[1], lang);
      return ({ en: `EQ preset: ${lbl}`, es: `Preajuste EQ: ${lbl}`, de: `EQ-Preset: ${lbl}` })[lang];
    }],
    [/^Créer un lien de partage invité pour « (.+) »\.\nDurée de validité en jours \(0 = illimité\) :$/, {
      en: 'Create a guest share link for “$1”.\nValidity in days (0 = unlimited):',
      es: 'Crear un enlace de invitado para « $1 ».\nValidez en días (0 = ilimitado):',
      de: 'Gast-Freigabelink für „$1“ erstellen.\nGültigkeit in Tagen (0 = unbegrenzt):',
    }],
    [/^Retiré du cache hors-ligne : (.+)$/, { en: 'Removed from offline cache: $1', es: 'Quitado de caché sin conexión: $1', de: 'Aus Offline-Cache entfernt: $1' }],
    [/^✈️ « (.+) » sauvegardé hors-ligne \((\d+)\/(\d+) titres\) !$/, {
      en: '✈️ “$1” saved offline ($2/$3 tracks)!',
      es: '¡✈️ « $1 » guardado sin conexión ($2/$3 pistas)!',
      de: '✈️ „$1“ offline gespeichert ($2/$3 Titel)!',
    }],
    [/^🎉 Bravo ! (.+) trouvé \(\+(\d+) pts\) !$/, {
      en: '🎉 Nice! $1 found (+$2 pts)!',
      es: '¡🎉 Bien! $1 acertado (+$2 pts)!',
      de: '🎉 Stark! $1 erraten (+$2 Pkt.)!',
    }],
    [/^Lancé sur (.+) !$/, { en: 'Started on $1!', es: '¡Iniciado en $1!', de: 'Auf $1 gestartet!' }],
    [/^Webhook (.+) OK \((.+)\)$/, { en: 'Webhook $1 OK ($2)', es: 'Webhook $1 OK ($2)', de: 'Webhook $1 OK ($2)' }],
    [/^([\d\s.,]+) artistes • ([\d\s.,]+) albums$/, { en: '$1 artists • $2 albums', es: '$1 artistas • $2 álbumes', de: '$1 Künstler • $2 Alben' }],
    [/^v2 enrichi : ([\d\s.,]+) \(([\d.]+)%\)$/, { en: 'v2 enriched: $1 ($2%)', es: 'v2 enriquecido: $1 ($2%)', de: 'v2 erweitert: $1 ($2%)' }],
    [/^Parcours du dossier musical : ([\d\s.,]+) MP3 détectés…(.*)$/, { en: 'Scanning music folder: $1 MP3s found…$2', es: 'Escaneando carpeta musical: $1 MP3 detectados…$2', de: 'Durchsuche Musikordner: $1 MP3s erkannt…$2' }],
    [/^Lecture des tags ID3 : ([\d\s.,]+) \/ ([\d\s.,]+) \((\d+)%\)…(.*)$/, { en: 'Reading ID3 tags: $1 / $2 ($3%)…$4', es: 'Leyendo etiquetas ID3: $1 / $2 ($3%)…$4', de: 'Lese ID3-Tags: $1 / $2 ($3%)…$4' }],
    [/^Analyse audio : ([\d\s.,]+) \/ ([\d\s.,]+) \((\d+)%\)…(.*)$/, { en: 'Audio analysis: $1 / $2 ($3%)…$4', es: 'Análisis de audio: $1 / $2 ($3%)…$4', de: 'Audioanalyse: $1 / $2 ($3%)…$4' }],
    [/^Terminé le (.+)$/, { en: 'Finished on $1', es: 'Terminado el $1', de: 'Abgeschlossen am $1' }],
    [/^sur (\d+) jour\(s\) actif\(s\)$/, { en: 'across $1 active day(s)', es: 'en $1 día(s) activo(s)', de: 'an $1 aktiven Tag(en)' }],
    [/^([\d\s.,]+) minutes cumulées$/, { en: '$1 total minutes', es: '$1 minutos acumulados', de: '$1 Minuten gesamt' }],
    [/^(\d+) titre\(s\) • Sauvegardé le (.+)$/, { en: '$1 track(s) • Saved on $2', es: '$1 pista(s) • Guardado el $2', de: '$1 Titel • Gespeichert am $2' }],
    [/^Mise à jour automatique • (.+)$/, { en: 'Auto-updated • $1', es: 'Actualización automática • $1', de: 'Automatisch aktualisiert • $1' }],
    [/^(\d+) titres • ([^•]+) • ([^•]+) • (\d+) BPM • énerg ([\d.]+)(.*)$/, {
      en: '$1 tracks • $2 • $3 • $4 BPM • energy $5$6',
      es: '$1 pistas • $2 • $3 • $4 BPM • energ. $5$6',
      de: '$1 Titel • $2 • $3 • $4 BPM • Energ. $5$6',
    }],
  ];

  function detectLang() {
    try {
      const qp = new URLSearchParams(window.location.search).get('lang');
      if (qp && LANGS[qp.toLowerCase()]) return qp.toLowerCase();
    } catch {}
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved && LANGS[saved]) return saved;
    } catch {}
    const navs = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || 'fr'];
    for (const l of navs) {
      const code = String(l || '').toLowerCase().slice(0, 2);
      if (LANGS[code]) return code;
    }
    return 'fr';
  }

  let currentLang = detectLang();
  const listeners = [];
  let applying = false;
  let observer = null;
  let pendingRaf = null;

  function translateText(raw, lang = currentLang) {
    if (raw == null) return '';
    const s = String(raw);
    if (lang === 'fr' || !LANGS[lang]) return s;
    const mPad = s.match(/^(\s*)([\s\S]*?)(\s*)$/);
    if (!mPad) return s;
    const [, lead, core, trail] = mPad;
    if (!core) return s;

    const hit = DICT[core];
    if (hit && hit[lang]) return lead + hit[lang] + trail;

    for (let i = 0; i < RULES.length; i++) {
      const [re, spec] = RULES[i];
      const m = core.match(re);
      if (m) {
        if (typeof spec === 'function') {
          const out = spec(m, lang);
          if (out != null) return lead + out + trail;
        } else if (spec[lang]) {
          const out = core.replace(re, spec[lang]);
          return lead + out + trail;
        }
      }
    }
    return s;
  }

  function tr(frText, vars) {
    let out = translateText(frText, currentLang);
    if (vars && typeof vars === 'object') {
      for (const [k, v] of Object.entries(vars)) {
        out = out.replaceAll(`{${k}}`, String(v ?? ''));
      }
    }
    return out;
  }

  // Protected elements whose text is user/music metadata (never auto-translate)
  const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'CODE', 'PRE', 'TEXTAREA', 'NOSCRIPT', 'SVG']);
  const DATA_SELECTORS = '[data-no-i18n], .lyrics-body, .room-msg, .sb-list, .meta-link, .album-title, .album-artist, .player-title, .player-sub, .party-title, .party-sub, .gsearch-t, .gsearch-s';
  const SAFE_IN_TBODY = 'button, a.btn, th, span.badge, span.pill, span.star-in-pl, span.pl-star, label, select, option, [data-i18n], td[colspan]';
  const TBODY_CELL_WHITELIST = new Set(['Actif', 'Désactivé', 'Expiré', 'Illimité', 'En veille', 'Aucun résultat', 'Sans artiste', 'Sans album', 'Sans année', 'Sans genre']);

  function isProtectedTextNode(node) {
    const p = node.parentElement;
    if (!p) return true;
    if (SKIP_TAGS.has(p.tagName)) return true;
    if (p.closest && p.closest(DATA_SELECTORS)) return true;
    if (p.closest && p.closest('tbody')) {
      if (p.closest(SAFE_IN_TBODY)) return false;
      const raw = (node.__i18nOrig !== undefined ? node.__i18nOrig : node.nodeValue || '').trim();
      if (TBODY_CELL_WHITELIST.has(raw)) return false;
      return true;
    }
    return false;
  }

  function applyAttr(el, attr, dataKey) {
    if (!el.hasAttribute(attr)) return;
    const cur = el.getAttribute(attr);
    const prevApplied = el.dataset[dataKey + 'Applied'];
    if (el.dataset[dataKey] === undefined || cur !== prevApplied) {
      el.dataset[dataKey] = cur;
    }
    const orig = el.dataset[dataKey];
    const next = translateText(orig, currentLang);
    if (cur !== next) el.setAttribute(attr, next);
    el.dataset[dataKey + 'Applied'] = next;
  }

  function applyDom(root) {
    const target = root || document.body;
    if (!target) return;
    applying = true;
    try {
      // Translate attributes on root + descendants
      const els = target.nodeType === 1
        ? [target, ...target.querySelectorAll('[title],[placeholder],[aria-label]')]
        : [];
      for (let i = 0; i < els.length; i++) {
        const el = els[i];
        if (SKIP_TAGS.has(el.tagName)) continue;
        applyAttr(el, 'title', 'i18nTitle');
        applyAttr(el, 'placeholder', 'i18nPh');
        applyAttr(el, 'aria-label', 'i18nAria');
      }

      // Translate text nodes
      const walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT, null);
      let node;
      while ((node = walker.nextNode())) {
        if (!node.nodeValue || !node.nodeValue.trim()) continue;
        if (isProtectedTextNode(node)) continue;
        if (node.__i18nOrig === undefined || node.nodeValue !== node.__i18nApplied) {
          node.__i18nOrig = node.nodeValue;
        }
        const next = translateText(node.__i18nOrig, currentLang);
        if (node.nodeValue !== next) node.nodeValue = next;
        node.__i18nApplied = next;
      }

      // Page title & <html lang>
      document.documentElement.lang = currentLang;
      if (!document.__i18nTitleOrig) document.__i18nTitleOrig = document.title;
      document.title = translateText(document.__i18nTitleOrig, currentLang);

      // Sync language switcher controls if present
      document.querySelectorAll('[data-lang-select]').forEach(sel => {
        if (sel.value !== currentLang) sel.value = currentLang;
      });
    } finally {
      applying = false;
    }
  }

  function startObserver() {
    if (observer || !document.body) return;
    observer = new MutationObserver(() => {
      if (applying || currentLang === 'fr') return;
      if (pendingRaf) return;
      pendingRaf = requestAnimationFrame(() => {
        pendingRaf = null;
        applyDom(document.body);
      });
    });
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  }

  function setLang(code) {
    const c = String(code || '').toLowerCase();
    if (!LANGS[c]) return;
    currentLang = c;
    try { localStorage.setItem(STORAGE_KEY, c); } catch {}
    applyDom(document.body);
    listeners.forEach(fn => { try { fn(c); } catch {} });
  }

  function onChange(fn) {
    if (typeof fn === 'function') listeners.push(fn);
  }

  // Wrap native confirm & prompt so dynamic JS calls automatically translate
  const _nativeConfirm = global.confirm ? global.confirm.bind(global) : null;
  const _nativePrompt = global.prompt ? global.prompt.bind(global) : null;
  if (_nativeConfirm) {
    global.confirm = msg => _nativeConfirm(translateText(msg, currentLang));
  }
  if (_nativePrompt) {
    global.prompt = (msg, def) => _nativePrompt(translateText(msg, currentLang), def);
  }

  global.I18N = {
    LANGS,
    SUPPORTED,
    DICT,
    RULES,
    get lang() { return currentLang; },
    locale: () => (LANGS[currentLang] || LANGS.fr).locale,
    setLang,
    t: tr,
    translateText,
    applyDom,
    startObserver,
    onChange,
  };
  global.tr = tr;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
      applyDom(document.body);
      startObserver();
    });
  } else {
    applyDom(document.body);
    startObserver();
  }
})(window);
