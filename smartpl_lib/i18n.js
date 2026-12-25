/* zikPR — Internationalization (FR / EN / ES / DE / FIL) */
(function (global) {
  'use strict';

  const STORAGE_KEY = 'smartpl_lang';
  const LANGS = {
    fr: { code: 'fr', short: 'FR', label: 'Français', flag: '🇫🇷', locale: 'fr-FR' },
    en: { code: 'en', short: 'EN', label: 'English',  flag: '🇬🇧', locale: 'en-US' },
    es: { code: 'es', short: 'ES', label: 'Español',  flag: '🇪🇸', locale: 'es-ES' },
    de: { code: 'de', short: 'DE', label: 'Deutsch',  flag: '🇩🇪', locale: 'de-DE' },
    tl: { code: 'tl', short: 'FIL', label: 'Filipino', flag: '🇵🇭', locale: 'fil-PH' },
  };
  const SUPPORTED = Object.keys(LANGS);

  // Exact-phrase dictionary: French source -> { en, es, de, tl }
  const DICT = {
    // Page & Login
    "zikPR — Bibliothèque musicale": { en: "zikPR — Music Library", es: "zikPR — Biblioteca musical", de: "zikPR — Musikbibliothek", tl: "zikPR — Aklatan ng Musika" },
    "Connectez-vous pour accéder à votre bibliothèque musicale.": { en: "Sign in to access your music library.", es: "Inicia sesión para acceder a tu biblioteca musical.", de: "Melde dich an, um auf deine Musikbibliothek zuzugreifen.", tl: "Mag-sign in upang ma-access ang iyong aklatan ng musika." },
    "Nom d'utilisateur": { en: "Username", es: "Nombre de usuario", de: "Benutzername", tl: "Username" },
    "Mot de passe": { en: "Password", es: "Contraseña", de: "Passwort", tl: "Password" },
    "Se connecter": { en: "Sign in", es: "Iniciar sesión", de: "Anmelden", tl: "Mag-sign in" },
    "Authentification requise.": { en: "Authentication required.", es: "Autenticación requerida.", de: "Anmeldung erforderlich.", tl: "Kinakailangan ang pag-sign in." },

    // Header, Navigation & Menu
    "Afficher / masquer la liste des artistes": { en: "Show / hide artist sidebar", es: "Mostrar / ocultar lista de artistas", de: "Künstlerliste ein-/ausblenden", tl: "Ipakita / itago ang listahan ng mga artista" },
    "Accueil — Bibliothèque": { en: "Home — Library", es: "Inicio — Biblioteca", de: "Startseite — Bibliothek", tl: "Home — Aklatan" },
    "Explorateur": { en: "Explorer", es: "Explorador", de: "Explorer", tl: "Explorer" },
    "Tableau de bord": { en: "Dashboard", es: "Panel", de: "Dashboard", tl: "Dashboard" },
    "Playlists": { en: "Playlists", es: "Playlists", de: "Playlists", tl: "Mga Playlist" },
    "Générateur": { en: "Generator", es: "Generador", de: "Generator", tl: "Generator" },
    "Rechercher… (/)": { en: "Search… (/)", es: "Buscar… (/)", de: "Suchen… (/)", tl: "Maghanap… (/)" },
    "Voir qui écoute quoi en ce moment": { en: "See who is listening right now", es: "Ver quién está escuchando ahora", de: "Sehen, wer gerade was hört", tl: "Tingnan kung sino ang nakikinig ngayon" },
    "En écoute": { en: "Listening", es: "Escuchando", de: "Hört zu", tl: "Nakikinig" },
    "Salons d'écoute commune & diffusion en direct": { en: "Listening rooms & live broadcast", es: "Salas de escucha y emisión en directo", de: "Gemeinsame Hörräume & Live-Stream", tl: "Mga silid ng pakikinig at live broadcast" },
    "Salons": { en: "Rooms", es: "Salas", de: "Räume", tl: "Mga Silid" },
    "Chargement…": { en: "Loading…", es: "Cargando…", de: "Wird geladen…", tl: "Naglo-load…" },
    "Menu & paramètres": { en: "Menu & settings", es: "Menú y ajustes", de: "Menü & Einstellungen", tl: "Menu at mga setting" },
    "⚙ Menu ▾": { en: "⚙ Menu ▾", es: "⚙ Menú ▾", de: "⚙ Menü ▾", tl: "⚙ Menu ▾" },
    "Langue": { en: "Language", es: "Idioma", de: "Sprache", tl: "Wika" },
    "Changer de langue": { en: "Switch language", es: "Cambiar idioma", de: "Sprache wechseln", tl: "Palitan ang wika" },
    "📊 Journal des écoutes": { en: "📊 Play history", es: "📊 Historial de reproducción", de: "📊 Wiedergabeprotokoll", tl: "📊 Kasaysayan ng pakikinig" },
    "🔊 Enceintes Alexa (Echo)": { en: "🔊 Alexa speakers (Echo)", es: "🔊 Altavoces Alexa (Echo)", de: "🔊 Alexa-Lautsprecher (Echo)", tl: "🔊 Mga speaker ng Alexa (Echo)" },
    "🩺 Audit de la bibliothèque": { en: "🩺 Library audit", es: "🩺 Auditoría de la biblioteca", de: "🩺 Bibliotheksprüfung", tl: "🩺 Pagsusuri ng aklatan" },
    "⟳ Scanner la bibliothèque": { en: "⟳ Scan library", es: "⟳ Escanear biblioteca", de: "⟳ Bibliothek scannen", tl: "⟳ I-scan ang aklatan" },
    "👥 Gérer les utilisateurs": { en: "👥 Manage users", es: "👥 Gestionar usuarios", de: "👥 Benutzer verwalten", tl: "👥 Pamahalaan ang mga user" },
    "🎯 Blind Test musical": { en: "🎯 Music Blind Test", es: "🎯 Blind Test musical", de: "🎯 Musik-Blindtest", tl: "🎯 Blind Test ng Musika" },
    "🔗 Mes liens partagés (invités)": { en: "🔗 My guest share links", es: "🔗 Mis enlaces compartidos", de: "🔗 Meine Gast-Freigabelinks", tl: "🔗 Mga ibinahaging link (bisita)" },
    "📲 Installer l'application": { en: "📲 Install app", es: "📲 Instalar aplicación", de: "📲 App installieren", tl: "📲 I-install ang app" },
    "📱 App Android & Auto (APK)": { en: "📱 Android & Auto App (APK)", es: "📱 App Android y Auto (APK)", de: "📱 Android & Auto App (APK)", tl: "📱 App sa Android at Auto (APK)" },
    "↻ Actualiser les données": { en: "↻ Refresh data", es: "↻ Actualizar datos", de: "↻ Daten aktualisieren", tl: "↻ I-refresh ang data" },
    "☀️ Basculer thème clair/sombre": { en: "☀️ Toggle light/dark theme", es: "☀️ Cambiar tema claro/oscuro", de: "☀️ Hell-/Dunkelmodus wechseln", tl: "☀️ Palitan ang maliwanag/madilim na tema" },
    "🌙 Passer en mode sombre": { en: "🌙 Switch to dark mode", es: "🌙 Cambiar a modo oscuro", de: "🌙 Zum Dunkelmodus wechseln", tl: "🌙 Lumipat sa madilim na tema" },
    "☀️ Passer en mode clair": { en: "☀️ Switch to light mode", es: "☀️ Cambiar a modo claro", de: "☀️ Zum Hellmodus wechseln", tl: "☀️ Lumipat sa maliwanag na tema" },
    "🔑 Changer mon mot de passe": { en: "🔑 Change my password", es: "🔑 Cambiar mi contraseña", de: "🔑 Mein Passwort ändern", tl: "🔑 Palitan ang aking password" },
    "⏻ Déconnexion": { en: "⏻ Sign out", es: "⏻ Cerrar sesión", de: "⏻ Abmelden", tl: "⏻ Mag-sign out" },

    // Sidebar & Now Playing
    "Artistes": { en: "Artists", es: "Artistas", de: "Künstler", tl: "Mga Artista" },
    "Masquer la barre latérale": { en: "Hide sidebar", es: "Ocultar barra lateral", de: "Seitenleiste ausblenden", tl: "Itago ang sidebar" },
    "Filtrer les artistes…": { en: "Filter artists…", es: "Filtrar artistas…", de: "Künstler filtern…", tl: "Salain ang mga artista…" },
    "En cours d'écoute": { en: "Now playing", es: "Reproduciendo ahora", de: "Wird gerade gehört", tl: "Kasalukuyang pinapakinggan" },
    "Masquer la barre": { en: "Hide bar", es: "Ocultar barra", de: "Leiste ausblenden", tl: "Itago ang bar" },
    "Masquer": { en: "Hide", es: "Ocultar", de: "Ausblenden", tl: "Itago" },
    "à l'instant": { en: "just now", es: "ahora mismo", de: "gerade eben", tl: "ngayon lang" },
    "il y a 1 min": { en: "1 min ago", es: "hace 1 min", de: "vor 1 Min.", tl: "1 min ang nakalipas" },
    "Ouvrir le salon": { en: "Open room", es: "Abrir sala", de: "Raum öffnen", tl: "Buksan ang silid" },
    "Rejoindre ce salon synchronisé": { en: "Join this synced room", es: "Unirse a esta sala sincronizada", de: "Diesem synchronen Raum beitreten", tl: "Sumali sa naka-sync na silid na ito" },
    "📻 Ouvrir": { en: "📻 Open", es: "📻 Abrir", de: "📻 Öffnen", tl: "📻 Buksan" },
    "📻 Rejoindre": { en: "📻 Join", es: "📻 Unirse", de: "📻 Beitreten", tl: "📻 Sumali" },
    "Écouter ce que X écoute": { en: "Listen along", es: "Escuchar lo mismo", de: "Mithören", tl: "Makinig kasabay" },
    "Lancer une radio infinie depuis ce morceau": { en: "Start infinite radio from this track", es: "Iniciar radio infinita desde esta pista", de: "Endlos-Radio ab diesem Titel starten", tl: "Simulan ang walang katapusang radyo mula sa kantang ito" },

    // Dashboard / Overview
    "Carte acoustique interactive": { en: "Interactive acoustic map", es: "Mapa acústico interactivo", de: "Interaktive Akustikkarte", tl: "Interaktibong mapa ng akustika" },
    "X:": { en: "X:", es: "X:", de: "X:", tl: "X:" },
    "Y:": { en: "Y:", es: "Y:", de: "Y:", tl: "Y:" },
    "Couleur:": { en: "Color:", es: "Color:", de: "Farbe:", tl: "Kulay:" },
    "BPM": { en: "BPM", es: "BPM", de: "BPM", tl: "BPM" },
    "Énergie": { en: "Energy", es: "Energía", de: "Energie", tl: "Enerhiya" },
    "Énerg": { en: "Energy", es: "Energ.", de: "Energ.", tl: "Energ." },
    "Brillance": { en: "Brightness", es: "Brillo", de: "Brillanz", tl: "Liwanag" },
    "Groove": { en: "Groove", es: "Groove", de: "Groove", tl: "Groove" },
    "Acoustique": { en: "Acoustic", es: "Acústica", de: "Akustik", tl: "Akustiko" },
    "Vocal": { en: "Vocal", es: "Vocal", de: "Gesang", tl: "Boses" },
    "Densité": { en: "Density", es: "Densidad", de: "Dichte", tl: "Densidad" },
    "Mode (Maj/Min)": { en: "Mode (Maj/Min)", es: "Modo (May/Men)", de: "Modus (Dur/Moll)", tl: "Modo (Maj/Min)" },
    "Genre": { en: "Genre", es: "Género", de: "Genre", tl: "Genre" },
    "Survolez un point pour inspecter ; cliquez pour trouver les morceaux similaires.": { en: "Hover a point to inspect; click to find similar tracks.", es: "Pasa el cursor para inspeccionar; haz clic para buscar pistas similares.", de: "Punkt überfahren zum Prüfen; klicken für ähnliche Titel.", tl: "Itapat ang cursor upang suriin; i-click upang makahanap ng katulad na kanta." },
    "Roue de Camelot (Tonalités v2) & Profil radar": { en: "Camelot Wheel (v2 Keys) & Radar Profile", es: "Rueda de Camelot (Tonalidades v2) y Perfil radar", de: "Camelot-Rad (v2-Tonarten) & Radarprofil", tl: "Gulong ng Camelot (Mga Tono v2) at Radar" },
    "Distribution des BPM": { en: "BPM distribution", es: "Distribución de BPM", de: "BPM-Verteilung", tl: "Distribusyon ng BPM" },
    "Distribution de l'Énergie": { en: "Energy distribution", es: "Distribución de energía", de: "Energieverteilung", tl: "Distribusyon ng Enerhiya" },
    "Répartition par décennie": { en: "Breakdown by decade", es: "Distribución por década", de: "Verteilung nach Jahrzehnt", tl: "Hati ayon sa dekada" },
    "Genres principaux": { en: "Top genres", es: "Géneros principales", de: "Top-Genres", tl: "Mga nangungunang genre" },
    "(cliquez sur un genre pour filtrer l'explorateur)": { en: "(click a genre to filter Explorer)", es: "(haz clic en un género para filtrar el Explorador)", de: "(Genre anklicken, um im Explorer zu filtern)", tl: "(i-click ang genre upang salain ang Explorer)" },
    "Titres indexés": { en: "Indexed tracks", es: "Pistas indexadas", de: "Indexierte Titel", tl: "Mga nakalistang kanta" },
    "Analyse audio": { en: "Audio analysis", es: "Análisis de audio", de: "Audioanalyse", tl: "Pagsusuri ng audio" },
    "Volume & Durée": { en: "Size & Duration", es: "Tamaño y duración", de: "Größe & Dauer", tl: "Laki at Tagal" },
    "Playlists en base": { en: "Saved playlists", es: "Playlists guardadas", de: "Gespeicherte Playlists", tl: "Mga naka-save na playlist" },
    "Prêtes à explorer / exporter": { en: "Ready to browse / export", es: "Listas para explorar / exportar", de: "Bereit zum Durchsuchen / Exportieren", tl: "Handang tuklasin / i-export" },
    "Tempo & Énergie moy.": { en: "Avg. Tempo & Energy", es: "Tempo y energía med.", de: "Ø Tempo & Energie", tl: "Karaniwang Tempo at Enerhiya" },
    "Texture moyenne (v2)": { en: "Avg. texture (v2)", es: "Textura media (v2)", de: "Ø Textur (v2)", tl: "Karaniwang tekstura (v2)" },
    "En attente d’analyses v2": { en: "Awaiting v2 analysis", es: "Esperando análisis v2", de: "Wartet auf v2-Analyse", tl: "Naghihintay ng pagsusuring v2" },
    "Aucun titre analysé pour afficher la carte.": { en: "No analyzed tracks to display on the map.", es: "No hay pistas analizadas para mostrar el mapa.", de: "Keine analysierten Titel für die Karte vorhanden.", tl: "Walang nasuring kanta upang ipakita ang mapa." },
    "Aucune donnée": { en: "No data", es: "Sin datos", de: "Keine Daten", tl: "Walang data" },
    "Ext: Maj": { en: "Out: Maj", es: "Ext: May", de: "Außen: Dur", tl: "Labas: Maj" },
    "Int: Min": { en: "In: Min", es: "Int: Men", de: "Innen: Moll", tl: "Loob: Min" },
    "Courbe bleue : Énergie (0-1) | Pointillés ambre : BPM (55-190)": { en: "Blue curve: Energy (0-1) | Amber dashed: BPM (55-190)", es: "Curva azul: Energía (0-1) | Punteado ámbar: BPM (55-190)", de: "Blaue Kurve: Energie (0–1) | Gelb gestrichelt: BPM (55–190)", tl: "Asul na kurba: Enerhiya (0-1) | Kahel na tuldok: BPM (55-190)" },

    // Library Subnav & Quick Mixes
    "Albums": { en: "Albums", es: "Álbumes", de: "Alben", tl: "Mga Album" },
    "Nouveaux albums": { en: "New albums", es: "Nuevos álbumes", de: "Neue Alben", tl: "Mga bagong album" },
    "Favoris ♥": { en: "Favorites ♥", es: "Favoritos ♥", de: "Favoriten ♥", tl: "Mga Paborito ♥" },
    "Écoutés récemment": { en: "Recently played", es: "Escuchados recientemente", de: "Zuletzt gehört", tl: "Kamakailang pinakinggan" },
    "Mes stats ✨": { en: "My stats ✨", es: "Mis estadísticas ✨", de: "Meine Stats ✨", tl: "Aking stats ✨" },
    "Pépites 📌": { en: "Gems 📌", es: "Joyas 📌", de: "Perlen 📌", tl: "Mga Hiyas 📌" },
    "Mix Duo 🤝": { en: "Duo Mix 🤝", es: "Mix Dúo 🤝", de: "Duo-Mix 🤝", tl: "Mix Duo 🤝" },
    "Rétro 📅": { en: "Time Machine 📅", es: "Retro 📅", de: "Zeitreise 📅", tl: "Retro 📅" },
    "Hors-ligne ✈️": { en: "Offline ✈️", es: "Sin conexión ✈️", de: "Offline ✈️", tl: "Offline ✈️" },
    "Mix 1 clic :": { en: "1-click mix:", es: "Mix 1 clic:", de: "1-Klick-Mix:", tl: "1-click na mix:" },
    "🔀 Lecture aléatoire": { en: "🔀 Shuffle play", es: "🔀 Reproducción aleatoria", de: "🔀 Zufallswiedergabe", tl: "🔀 Random na tugtog" },
    "Lecture aléatoire": { en: "Shuffle play", es: "Reproducción aleatoria", de: "Zufallswiedergabe", tl: "Random na tugtog" },
    "Lancer une lecture aléatoire dans toute la bibliothèque": { en: "Start random playback across the entire library", es: "Iniciar reproducción aleatoria en toda la biblioteca", de: "Zufallswiedergabe in der gesamten Bibliothek starten", tl: "Simulan ang random na tugtog sa buong aklatan" },
    "Lancer 50 titres au hasard dans toute la bibliothèque": { en: "Play 50 random tracks from the entire library", es: "Reproducir 50 pistas aleatorias de toda la biblioteca", de: "50 zufällige Titel aus der gesamten Bibliothek abspielen", tl: "Patugtugin ang 50 random na kanta mula sa buong aklatan" },
    "🌙 Calme": { en: "🌙 Chill", es: "🌙 Calma", de: "🌙 Entspannt", tl: "🌙 Kalmado" },
    "⚡ Énergique": { en: "⚡ Energetic", es: "⚡ Enérgico", de: "⚡ Energetisch", tl: "⚡ Masigla" },
    "🎉 Soirée": { en: "🎉 Party", es: "🎉 Fiesta", de: "🎉 Party", tl: "🎉 Party" },
    "🌌 Nocturne": { en: "🌌 Late Night", es: "🌌 Nocturno", de: "🌌 Nachts", tl: "🌌 Panggabi" },
    "🎯 Focus": { en: "🎯 Focus", es: "🎯 Enfoque", de: "🎯 Fokus", tl: "🎯 Pokus" },
    "🎸 Acoustique": { en: "🎸 Acoustic", es: "🎸 Acústico", de: "🎸 Akustisch", tl: "🎸 Akustiko" },
    "♥ Mix favoris": { en: "♥ Favorites Mix", es: "♥ Mix favoritos", de: "♥ Favoriten-Mix", tl: "♥ Mix ng paborito" },
    "🧭 Oubliés": { en: "🧭 Forgotten", es: "🧭 Olvidados", de: "🧭 Vergessen", tl: "🧭 Nakalimutan" },
    "🆕 Nouveautés": { en: "🆕 New additions", es: "🆕 Novedades", de: "🆕 Neuzugänge", tl: "🆕 Mga bago" },
    "🎲 Album surprise": { en: "🎲 Surprise album", es: "🎲 Álbum sorpresa", de: "🎲 Überraschungsalbum", tl: "🎲 Sorpresang album" },
    "🎯 Blind Test": { en: "🎯 Blind Test", es: "🎯 Blind Test", de: "🎯 Blindtest", tl: "🎯 Blind Test" },

    // Library Albums / Artists / Detail
    "Rechercher un album ou un artiste…": { en: "Search an album or artist…", es: "Buscar un álbum o artista…", de: "Album oder Künstler suchen…", tl: "Maghanap ng album o artista…" },
    "Rechercher un artiste…": { en: "Search an artist…", es: "Buscar un artista…", de: "Künstler suchen…", tl: "Maghanap ng artista…" },
    "Aléatoires (découverte)": { en: "Random (discovery)", es: "Aleatorios (descubrimiento)", de: "Zufällig (Entdeckung)", tl: "Random (pagtuklas)" },
    "Ajoutés récemment": { en: "Recently added", es: "Añadidos recientemente", de: "Zuletzt hinzugefügt", tl: "Kamakailang idinagdag" },
    "Par artiste (A→Z)": { en: "By artist (A→Z)", es: "Por artista (A→Z)", de: "Nach Künstler (A→Z)", tl: "Ayon sa artista (A→Z)" },
    "Par album (A→Z)": { en: "By album (A→Z)", es: "Por álbum (A→Z)", de: "Nach Album (A→Z)", tl: "Ayon sa album (A→Z)" },
    "Année (récent → ancien)": { en: "Year (newest → oldest)", es: "Año (reciente → antiguo)", de: "Jahr (neu → alt)", tl: "Taon (pinakabago → luma)" },
    "Année (ancien → récent)": { en: "Year (oldest → newest)", es: "Año (antiguo → reciente)", de: "Jahr (alt → neu)", tl: "Taon (luma → pinakabago)" },
    "Aucun album trouvé.": { en: "No albums found.", es: "No se encontraron álbumes.", de: "Keine Alben gefunden.", tl: "Walang nahanap na album." },
    "Aucun artiste trouvé.": { en: "No artists found.", es: "No se encontraron artistas.", de: "Keine Künstler gefunden.", tl: "Walang nahanap na artista." },
    "Rechercher": { en: "Search", es: "Buscar", de: "Suchen", tl: "Hanapin" },
    "← Retour": { en: "← Back", es: "← Volver", de: "← Zurück", tl: "← Bumalik" },
    "▶ Lire l'album": { en: "▶ Play album", es: "▶ Reproducir álbum", de: "▶ Album abspielen", tl: "▶ Patugtugin ang album" },
    "⤵ Lire ensuite": { en: "⤵ Play next", es: "⤵ Reproducir después", de: "⤵ Als Nächstes", tl: "⤵ Patugtugin sunod" },
    "↓ Télécharger l'album (ZIP)": { en: "↓ Download album (ZIP)", es: "↓ Descargar álbum (ZIP)", de: "↓ Album herunterladen (ZIP)", tl: "↓ I-download ang album (ZIP)" },
    "+ Ajouter à la file": { en: "+ Add to queue", es: "+ Añadir a la cola", de: "+ Zur Warteschlange", tl: "+ Idagdag sa pila" },
    "+ Ajouter à une playlist": { en: "+ Add to playlist", es: "+ Añadir a una playlist", de: "+ Zu Playlist hinzufügen", tl: "+ Idagdag sa playlist" },
    "🔗 Lien": { en: "🔗 Link", es: "🔗 Enlace", de: "🔗 Link", tl: "🔗 Link" },
    "🌐 Invité": { en: "🌐 Guest", es: "🌐 Invitado", de: "🌐 Gast-Link", tl: "🌐 Bisita" },
    "📌 Pépite": { en: "📌 Gem", es: "📌 Joya", de: "📌 Perle", tl: "📌 Hiyas" },
    "✈️ Hors-ligne": { en: "✈️ Offline", es: "✈️ Sin conexión", de: "✈️ Offline", tl: "✈️ Offline" },
    "✈️ En cache ✓": { en: "✈️ Cached ✓", es: "✈️ En caché ✓", de: "✈️ Gespeichert ✓", tl: "✈️ Naka-cache ✓" },
    "♥ Dans mes favoris": { en: "♥ In my favorites", es: "♥ En mis favoritos", de: "♥ In Favoriten", tl: "♥ Nasa paborito ko" },
    "♡ Ajouter aux favoris": { en: "♡ Add to favorites", es: "♡ Añadir a favoritos", de: "♡ Zu Favoriten", tl: "♡ Idagdag sa paborito" },
    "♥ Artiste favori": { en: "♥ Favorite artist", es: "♥ Artista favorito", de: "♥ Lieblingskünstler", tl: "♥ Paboritong artista" },
    "Radio acoustique autour de cet artiste": { en: "Acoustic radio based on this artist", es: "Radio acústica basada en este artista", de: "Akustik-Radio zu diesem Künstler", tl: "Akustikong radyo batay sa artistang ito" },
    "Envoyer cet album vers vos enceintes Amazon Echo": { en: "Send this album to your Amazon Echo speakers", es: "Enviar este álbum a tus altavoces Amazon Echo", de: "Dieses Album an deine Amazon Echo-Lautsprecher senden", tl: "Ipadala ang album na ito sa iyong mga Amazon Echo speaker" },
    "Insérer cet album juste après le titre en cours": { en: "Insert this album right after current track", es: "Insertar este álbum justo después de la pista actual", de: "Dieses Album direkt nach dem aktuellen Titel einfügen", tl: "Isingit ang album na ito kasunod ng kasalukuyang kanta" },
    "Télécharger tous les MP3 de l'album (+ pochette) en archive ZIP": { en: "Download all album MP3s (+ cover) as ZIP", es: "Descargar todos los MP3 del álbum (+ portada) en ZIP", de: "Alle MP3s des Albums (+ Cover) als ZIP herunterladen", tl: "I-download lahat ng MP3 ng album (+ pabalat) bilang ZIP" },
    "Copier un lien direct vers cet album": { en: "Copy direct link to this album", es: "Copiar enlace directo a este álbum", de: "Direktlink zu diesem Album kopieren", tl: "Kopyahin ang direktang link sa album na ito" },
    "Recommander cet album sur le Mur des pépites": { en: "Recommend this album on the Gems Wall", es: "Recomendar este álbum en el Muro de joyas", de: "Dieses Album an der Perlenwand empfehlen", tl: "Irekomenda ang album na ito sa Pader ng mga Hiyas" },
    "Mettre cet album en cache pour l'écoute hors-ligne": { en: "Cache this album for offline listening", es: "Guardar este álbum en caché para escuchar sin conexión", de: "Dieses Album für Offline-Wiedergabe speichern", tl: "I-save ang album na ito para sa offline na pakikinig" },
    "Envoyer cet artiste vers vos enceintes Amazon Echo": { en: "Send this artist to your Amazon Echo speakers", es: "Enviar este artista a tus altavoces Amazon Echo", de: "Diesen Künstler an deine Amazon Echo-Lautsprecher senden", tl: "Ipadala ang artistang ito sa iyong mga Amazon Echo speaker" },
    "Copier un lien direct vers cet artiste": { en: "Copy direct link to this artist", es: "Copiar enlace directo a este artista", de: "Direktlink zu diesem Künstler kopieren", tl: "Kopyahin ang direktang link sa artistang ito" },
    "▶ Tout écouter": { en: "▶ Play all", es: "▶ Reproducir todo", de: "▶ Alle abspielen", tl: "▶ Patugtugin lahat" },
    "Aucun favori pour le moment (cliquez sur ♥ sur un titre ou un album, ou mettez une étoile dans DSub).": { en: "No favorites yet (click ♥ on a track or album, or star items in DSub).", es: "Sin favoritos todavía (haz clic en ♥ en una pista o álbum, o marca con estrella en DSub).", de: "Noch keine Favoriten (klicke auf ♥ bei einem Titel oder Album oder markiere sie in DSub).", tl: "Wala pang paborito (i-click ang ♥ sa kanta o album, o maglagay ng bituin sa DSub)." },
    "Aucune écoute enregistrée pour le moment.": { en: "No plays recorded yet.", es: "Ninguna reproducción registrada aún.", de: "Noch keine Wiedergaben aufgezeichnet.", tl: "Wala pang naitalang pakikinig." },
    "▶ Réécouter": { en: "▶ Replay", es: "▶ Volver a escuchar", de: "▶ Erneut abspielen", tl: "▶ Patugtugin muli" },
    "Écouté le": { en: "Played on", es: "Escuchado el", de: "Gehört am", tl: "Pinakinggan noong" },
    "Artiste inconnu": { en: "Unknown artist", es: "Artista desconocido", de: "Unbekannter Künstler", tl: "Hindi kilalang artista" },
    "Album inconnu": { en: "Unknown album", es: "Álbum desconocido", de: "Unbekanntes Album", tl: "Hindi kilalang album" },
    "(Sans titre)": { en: "(Untitled)", es: "(Sin título)", de: "(Ohne Titel)", tl: "(Walang pamagat)" },
    "Sans titre": { en: "Untitled", es: "Sin título", de: "Ohne Titel", tl: "Walang pamagat" },

    // Explorer
    "Rechercher artiste, titre, album…": { en: "Search artist, title, album…", es: "Buscar artista, título, álbum…", de: "Künstler, Titel, Album suchen…", tl: "Maghanap ng artista, kanta, album…" },
    "Tous les genres": { en: "All genres", es: "Todos los géneros", de: "Alle Genres", tl: "Lahat ng genre" },
    "BPM min": { en: "Min BPM", es: "BPM mín", de: "Min. BPM", tl: "Min BPM" },
    "BPM max": { en: "Max BPM", es: "BPM máx", de: "Max. BPM", tl: "Max BPM" },
    "Énerg min": { en: "Min energy", es: "Energ. mín", de: "Min. Energ.", tl: "Min energ." },
    "Énergie minimum (0.0 à 1.0)": { en: "Minimum energy (0.0 to 1.0)", es: "Energía mínima (0.0 a 1.0)", de: "Minimale Energie (0.0 bis 1.0)", tl: "Pinakamababang enerhiya (0.0 hanggang 1.0)" },
    "Énerg max": { en: "Max energy", es: "Energ. máx", de: "Max. Energ.", tl: "Max energ." },
    "Énergie maximum (0.0 à 1.0)": { en: "Maximum energy (0.0 to 1.0)", es: "Energía máxima (0.0 a 1.0)", de: "Maximale Energie (0.0 bis 1.0)", tl: "Pinakamataas na enerhiya (0.0 hanggang 1.0)" },
    "Année ≥": { en: "Year ≥", es: "Año ≥", de: "Jahr ≥", tl: "Taon ≥" },
    "Année ≤": { en: "Year ≤", es: "Año ≤", de: "Jahr ≤", tl: "Taon ≤" },
    "Mode : tous": { en: "Mode: all", es: "Modo: todos", de: "Modus: alle", tl: "Modo: lahat" },
    "Majeur": { en: "Major", es: "Mayor", de: "Dur", tl: "Major" },
    "Mineur": { en: "Minor", es: "Menor", de: "Moll", tl: "Minor" },
    "Texture : toutes": { en: "Texture: all", es: "Textura: todas", de: "Textur: alle", tl: "Tekstura: lahat" },
    "Acoustique (≥ 0.55)": { en: "Acoustic (≥ 0.55)", es: "Acústica (≥ 0.55)", de: "Akustisch (≥ 0.55)", tl: "Akustiko (≥ 0.55)" },
    "Électronique / compressé (≤ 0.45)": { en: "Electronic / compressed (≤ 0.45)", es: "Electrónica / comprimida (≤ 0.45)", de: "Elektronisch / komprimiert (≤ 0.45)", tl: "Elektroniko / compressed (≤ 0.45)" },
    "Voix : toutes": { en: "Vocals: all", es: "Voz: todas", de: "Gesang: alle", tl: "Boses: lahat" },
    "Plutôt instrumental (≤ 0.42)": { en: "Mostly instrumental (≤ 0.42)", es: "Más instrumental (≤ 0.42)", de: "Eher instrumental (≤ 0.42)", tl: "Karamihan instrumental (≤ 0.42)" },
    "Plutôt vocal (≥ 0.50)": { en: "Mostly vocal (≥ 0.50)", es: "Más vocal (≥ 0.50)", de: "Eher vokal (≥ 0.50)", tl: "Karamihan may boses (≥ 0.50)" },
    "Timbre : tous": { en: "Timbre: all", es: "Timbre: todos", de: "Klangfarbe: alle", tl: "Timbre: lahat" },
    "Sombre / chaud (≤ 0.35)": { en: "Dark / warm (≤ 0.35)", es: "Oscuro / cálido (≤ 0.35)", de: "Dunkel / warm (≤ 0.35)", tl: "Madilim / mainit (≤ 0.35)" },
    "Brillant (≥ 0.55)": { en: "Bright (≥ 0.55)", es: "Brillante (≥ 0.55)", de: "Hell / brillant (≥ 0.55)", tl: "Maliwanag (≥ 0.55)" },
    "Analyse : tous": { en: "Analysis: all", es: "Análisis: todos", de: "Analyse: alle", tl: "Pagsusuri: lahat" },
    "Analysés (v1+v2)": { en: "Analyzed (v1+v2)", es: "Analizados (v1+v2)", de: "Analysiert (v1+v2)", tl: "Nasuri (v1+v2)" },
    "v2 enrichi": { en: "v2 enriched", es: "v2 enriquecido", de: "v2 erweitert", tl: "Pinagyamang v2" },
    "Non analysés": { en: "Not analyzed", es: "Sin analizar", de: "Nicht analysiert", tl: "Hindi pa nasuri" },
    "Playlists : tous": { en: "Playlists: all", es: "Playlists: todas", de: "Playlists: alle", tl: "Mga Playlist: lahat" },
    "Inédits (hors playlists)": { en: "Unused (not in playlists)", es: "Inéditos (fuera de playlists)", de: "Unbenutzt (nicht in Playlists)", tl: "Wala pa sa playlist" },
    "Déjà en playlist (★)": { en: "Already in playlist (★)", es: "Ya en playlist (★)", de: "Bereits in Playlist (★)", tl: "Nasa playlist na (★)" },
    "Filtrer": { en: "Filter", es: "Filtrar", de: "Filtern", tl: "Salain" },
    "Réinitialiser": { en: "Reset", es: "Restablecer", de: "Zurücksetzen", tl: "I-reset" },
    "Artiste": { en: "Artist", es: "Artista", de: "Künstler", tl: "Artista" },
    "Titre": { en: "Title", es: "Título", de: "Titel", tl: "Pamagat" },
    "Titres": { en: "Tracks", es: "Pistas", de: "Titel", tl: "Mga Kanta" },
    "Album": { en: "Album", es: "Álbum", de: "Album", tl: "Album" },
    "Année": { en: "Year", es: "Año", de: "Jahr", tl: "Taon" },
    "Tonalité": { en: "Key", es: "Tonalidad", de: "Tonart", tl: "Tono" },
    "Durée": { en: "Duration", es: "Duración", de: "Dauer", tl: "Tagal" },
    "← Précédent": { en: "← Previous", es: "← Anterior", de: "← Zurück", tl: "← Nakaraan" },
    "Suivant →": { en: "Next →", es: "Siguiente →", de: "Weiter →", tl: "Susunod →" },
    "Aucun résultat": { en: "No results", es: "Sin resultados", de: "Keine Ergebnisse", tl: "Walang resulta" },

    // Track row action tooltips
    "Écouter": { en: "Play", es: "Reproducir", de: "Abspielen", tl: "Patugtugin" },
    "▶ Écouter": { en: "▶ Play", es: "▶ Reproducir", de: "▶ Abspielen", tl: "▶ Patugtugin" },
    "▶ Lire": { en: "▶ Play", es: "▶ Reproducir", de: "▶ Abspielen", tl: "▶ Patugtugin" },
    "Lire ensuite": { en: "Play next", es: "Reproducir después", de: "Als Nächstes abspielen", tl: "Patugtugin sunod" },
    "Ajouter à la file": { en: "Add to queue", es: "Añadir a la cola", de: "Zur Warteschlange hinzufügen", tl: "Idagdag sa pila" },
    "Ajouter à la file de lecture": { en: "Add to playback queue", es: "Añadir a la cola de reproducción", de: "Zur Wiedergabeliste hinzufügen", tl: "Idagdag sa pila ng tugtog" },
    "Ajouter à une playlist": { en: "Add to playlist", es: "Añadir a una playlist", de: "Zu Playlist hinzufügen", tl: "Idagdag sa playlist" },
    "Télécharger ce MP3": { en: "Download this MP3", es: "Descargar este MP3", de: "Diese MP3 herunterladen", tl: "I-download ang MP3 na ito" },
    "Partager ce morceau": { en: "Share this track", es: "Compartir esta pista", de: "Diesen Titel teilen", tl: "Ibahagi ang kantang ito" },
    "Ajouter aux favoris": { en: "Add to favorites", es: "Añadir a favoritos", de: "Zu Favoriten hinzufügen", tl: "Idagdag sa paborito" },
    "Retirer des favoris": { en: "Remove from favorites", es: "Quitar de favoritos", de: "Aus Favoriten entfernen", tl: "Alisin sa paborito" },
    "Afficher les morceaux acoustiquement les plus proches": { en: "Show acoustically closest tracks", es: "Mostrar pistas acústicamente más cercanas", de: "Akustisch ähnlichste Titel anzeigen", tl: "Ipakita ang mga kantang pinakamalapit ang tunog" },
    "Similaires": { en: "Similar", es: "Similares", de: "Ähnliche", tl: "Katulad" },
    "Proximité": { en: "Match", es: "Similitud", de: "Ähnlichkeit", tl: "Pagkakatulad" },
    "∞ Radio infinie": { en: "∞ Infinite Radio", es: "∞ Radio infinita", de: "∞ Endlos-Radio", tl: "∞ Walang hanggang Radyo" },
    "Lancer la Radio infinie (Auto-DJ) à partir de ce titre": { en: "Start Infinite Radio (Auto-DJ) from this track", es: "Iniciar Radio infinita (Auto-DJ) desde esta pista", de: "Endlos-Radio (Auto-DJ) ab diesem Titel starten", tl: "Simulan ang Walang hanggang Radyo (Auto-DJ) mula sa kantang ito" },
    "Recherche des titres acoustiquement proches…": { en: "Finding acoustically similar tracks…", es: "Buscando pistas acústicamente similares…", de: "Suche akustisch ähnliche Titel…", tl: "Naghahanap ng mga kantang katulad ang tunog…" },

    // Playlists
    "Mes playlists": { en: "My playlists", es: "Mis playlists", de: "Meine Playlists", tl: "Aking mga playlist" },
    "Créer une playlist dynamique basée sur des règles": { en: "Create a rule-based smart playlist", es: "Crear una playlist dinámica basada en reglas", de: "Regelbasierte dynamische Playlist erstellen", tl: "Gumawa ng smart playlist batay sa mga patakaran" },
    "+ Dynamique ⚡": { en: "+ Smart ⚡", es: "+ Dinámica ⚡", de: "+ Dynamisch ⚡", tl: "+ Smart ⚡" },
    "Filtrer les playlists…": { en: "Filter playlists…", es: "Filtrar playlists…", de: "Playlists filtern…", tl: "Salain ang mga playlist…" },
    "Ordre de tri des playlists": { en: "Playlist sort order", es: "Orden de las playlists", de: "Sortierreihenfolge der Playlists", tl: "Ayos ng pagkakasunod ng mga playlist" },
    "Nom (A → Z)": { en: "Name (A → Z)", es: "Nombre (A → Z)", de: "Name (A → Z)", tl: "Pangalan (A → Z)" },
    "Nom (Z → A)": { en: "Name (Z → A)", es: "Nombre (Z → A)", de: "Name (Z → A)", tl: "Pangalan (Z → A)" },
    "Récentes": { en: "Recent", es: "Recientes", de: "Neueste", tl: "Kamakailan" },
    "Nb titres ↓": { en: "Track count ↓", es: "N.º pistas ↓", de: "Titelanzahl ↓", tl: "Bilang ng kanta ↓" },
    "Sélectionnez une playlist à gauche pour voir sa courbe BPM/énergie, son profil acoustique et ses pistes.": { en: "Select a playlist on the left to view its BPM/energy curve, acoustic profile, and tracks.", es: "Selecciona una playlist a la izquierda para ver su curva BPM/energía, perfil acústico y pistas.", de: "Wähle links eine Playlist aus, um BPM-/Energiekurve, Akustikprofil und Titel zu sehen.", tl: "Pumili ng playlist sa kaliwa upang makita ang kurba ng BPM/enerhiya, akustikong profile, at mga kanta." },
    "Aucune playlist": { en: "No playlists", es: "Sin playlists", de: "Keine Playlists", tl: "Walang playlist" },
    "Chargement de la playlist…": { en: "Loading playlist…", es: "Cargando playlist…", de: "Playlist wird geladen…", tl: "Naglo-load ng playlist…" },
    "⚡ Dynamique": { en: "⚡ Smart", es: "⚡ Dinámica", de: "⚡ Dynamisch", tl: "⚡ Smart" },
    "🔒 Privée": { en: "🔒 Private", es: "🔒 Privada", de: "🔒 Privat", tl: "🔒 Pribado" },
    "🌐 Publique": { en: "🌐 Public", es: "🌐 Pública", de: "🌐 Öffentlich", tl: "🌐 Publiko" },
    "🤝 Collaborative": { en: "🤝 Collaborative", es: "🤝 Colaborativa", de: "🤝 Kollaborativ", tl: "🤝 Kolaboratibo" },
    "Playlist privée": { en: "Private playlist", es: "Playlist privada", de: "Private Playlist", tl: "Pribadong playlist" },
    "Playlist dynamique (règles)": { en: "Smart playlist (rules)", es: "Playlist dinámica (reglas)", de: "Dynamische Playlist (Regeln)", tl: "Smart playlist (mga patakaran)" },
    "Playlist collaborative": { en: "Collaborative playlist", es: "Playlist colaborativa", de: "Kollaborative Playlist", tl: "Kolaboratibong playlist" },
    "Visible uniquement par vous et les admins": { en: "Visible only to you and admins", es: "Visible solo para ti y administradores", de: "Nur für dich und Admins sichtbar", tl: "Makikita lamang mo at ng mga admin" },
    "Visible par tous les utilisateurs": { en: "Visible to all users", es: "Visible para todos los usuarios", de: "Für alle Benutzer sichtbar", tl: "Makikita ng lahat ng user" },
    "Évaluée dynamiquement à chaque ouverture": { en: "Dynamically evaluated on every open", es: "Evaluada dinámicamente al abrir", de: "Wird bei jedem Öffnen dynamisch aktualisiert", tl: "Kusang ina-update sa bawat pagbukas" },
    "Tous les utilisateurs peuvent ajouter des titres": { en: "All users can add tracks", es: "Todos los usuarios pueden añadir pistas", de: "Alle Benutzer können Titel hinzufügen", tl: "Lahat ng user ay maaaring magdagdag ng kanta" },
    "Écouter à partir de cette piste": { en: "Play from this track", es: "Reproducir desde esta pista", de: "Ab diesem Titel abspielen", tl: "Patugtugin mula sa kantang ito" },
    "Retirer cette piste de la playlist": { en: "Remove this track from playlist", es: "Quitar esta pista de la playlist", de: "Diesen Titel aus Playlist entfernen", tl: "Alisin ang kantang ito sa playlist" },
    "▶ Lire la playlist": { en: "▶ Play playlist", es: "▶ Reproducir playlist", de: "▶ Playlist abspielen", tl: "▶ Patugtugin ang playlist" },
    "Envoyer cette playlist vers vos enceintes Amazon Echo": { en: "Send this playlist to your Amazon Echo speakers", es: "Enviar esta playlist a tus altavoces Amazon Echo", de: "Diese Playlist an deine Amazon Echo-Lautsprecher senden", tl: "Ipadala ang playlist na ito sa iyong mga Amazon Echo speaker" },
    "↻ Rafraîchir": { en: "↻ Refresh", es: "↻ Actualizar", de: "↻ Aktualisieren", tl: "↻ I-refresh" },
    "Recalculer la sélection dynamique": { en: "Recalculate smart selection", es: "Recalcular selección dinámica", de: "Dynamische Auswahl neu berechnen", tl: "Muling kalkulahin ang smart selection" },
    "✎ Règles": { en: "✎ Rules", es: "✎ Reglas", de: "✎ Regeln", tl: "✎ Mga Patakaran" },
    "↓ Télécharger (ZIP)": { en: "↓ Download (ZIP)", es: "↓ Descargar (ZIP)", de: "↓ Herunterladen (ZIP)", tl: "↓ I-download (ZIP)" },
    "Télécharger tous les MP3 de la playlist (+ M3U8) en archive ZIP": { en: "Download all playlist MP3s (+ M3U8) as ZIP", es: "Descargar todos los MP3 de la playlist (+ M3U8) en ZIP", de: "Alle MP3s der Playlist (+ M3U8) als ZIP herunterladen", tl: "I-download lahat ng MP3 ng playlist (+ M3U8) bilang ZIP" },
    "↓ M3U8 (relatif)": { en: "↓ M3U8 (relative)", es: "↓ M3U8 (relativo)", de: "↓ M3U8 (relativ)", tl: "↓ M3U8 (relatibo)" },
    "↓ M3U8 (absolu)": { en: "↓ M3U8 (absolute)", es: "↓ M3U8 (absoluto)", de: "↓ M3U8 (absolut)", tl: "↓ M3U8 (absoluto)" },
    "Copier un lien direct vers cette playlist": { en: "Copy direct link to this playlist", es: "Copiar enlace directo a esta playlist", de: "Direktlink zu dieser Playlist kopieren", tl: "Kopyahin ang direktang link sa playlist na ito" },
    "Créer un lien invité temporaire (sans compte)": { en: "Create temporary guest link (no account needed)", es: "Crear enlace temporal de invitado (sin cuenta)", de: "Temporären Gast-Link erstellen (ohne Konto)", tl: "Gumawa ng pansamantalang link para sa bisita (walang account)" },
    "Mettre cette playlist en cache pour l'écoute hors-ligne": { en: "Cache this playlist for offline listening", es: "Guardar esta playlist en caché para escuchar sin conexión", de: "Diese Playlist für Offline-Wiedergabe speichern", tl: "I-save ang playlist na ito para sa offline na pakikinig" },
    "Créer similaire": { en: "Create similar", es: "Crear similar", de: "Ähnliche erstellen", tl: "Gumawa ng katulad" },
    "Renommer": { en: "Rename", es: "Renombrar", de: "Umbenennen", tl: "Palitan ng pangalan" },
    "🌐 Rendre publique": { en: "🌐 Make public", es: "🌐 Hacer pública", de: "🌐 Öffentlich machen", tl: "🌐 Gawing publiko" },
    "🔒 Rendre privée": { en: "🔒 Make private", es: "🔒 Hacer privada", de: "🔒 Privat machen", tl: "🔒 Gawing pribado" },
    "🤝 Désactiver collaboratif": { en: "🤝 Disable collaborative", es: "🤝 Desactivar colaborativa", de: "🤝 Kollaborativ deaktivieren", tl: "🤝 I-off ang kolaboratibo" },
    "🤝 Rendre collaborative": { en: "🤝 Make collaborative", es: "🤝 Hacer colaborativa", de: "🤝 Kollaborativ machen", tl: "🤝 Gawing kolaboratibo" },
    "Supprimer": { en: "Delete", es: "Eliminar", de: "Löschen", tl: "Tanggalin" },
    "Courbe de progression (Énergie & BPM)": { en: "Flow curve (Energy & BPM)", es: "Curva de progresión (Energía y BPM)", de: "Verlaufskurve (Energie & BPM)", tl: "Kurba ng daloy (Enerhiya at BPM)" },
    "Profil vs bibliothèque": { en: "Profile vs library", es: "Perfil vs biblioteca", de: "Profil vs. Bibliothek", tl: "Profile kumpara sa aklatan" },
    "Aucun titre encore analysé audio dans cette playlist.": { en: "No audio-analyzed tracks in this playlist yet.", es: "Aún no hay pistas analizadas en esta playlist.", de: "Noch keine audioanalysierten Titel in dieser Playlist.", tl: "Wala pang nasuring kanta sa playlist na ito." },
    "Playlist supprimée.": { en: "Playlist deleted.", es: "Playlist eliminada.", de: "Playlist gelöscht.", tl: "Tinanggal ang playlist." },
    "Playlist passée en mode collaboratif (publique) 🤝.": { en: "Playlist is now collaborative (public) 🤝.", es: "Playlist ahora es colaborativa (pública) 🤝.", de: "Playlist ist jetzt kollaborativ (öffentlich) 🤝.", tl: "Kolaboratibo na ang playlist (publiko) 🤝." },
    "Mode collaboratif désactivé.": { en: "Collaborative mode disabled.", es: "Modo colaborativo desactivado.", de: "Kollaborativer Modus deaktiviert.", tl: "Naka-off ang kolaboratibong mode." },
    "Nouveau nom pour la playlist :": { en: "New name for the playlist:", es: "Nuevo nombre para la playlist:", de: "Neuer Name für die Playlist:", tl: "Bagong pangalan para sa playlist:" },
    "Piste retirée de la playlist.": { en: "Track removed from playlist.", es: "Pista eliminada de la playlist.", de: "Titel aus Playlist entfernt.", tl: "Inalis ang kanta sa playlist." },
    "Aucune playlist modifiable. Créez-en une ci-dessous :": { en: "No editable playlist. Create one below:", es: "Sin playlists editables. Crea una abajo:", de: "Keine bearbeitbare Playlist. Erstelle unten eine:", tl: "Walang ma-edit na playlist. Gumawa sa ibaba:" },
    "Ou créer une nouvelle playlist :": { en: "Or create a new playlist:", es: "O crear una nueva playlist:", de: "Oder neue Playlist erstellen:", tl: "O gumawa ng bagong playlist:" },
    "Nom de la playlist…": { en: "Playlist name…", es: "Nombre de la playlist…", de: "Name der Playlist…", tl: "Pangalan ng playlist…" },
    "Créer & ajouter": { en: "Create & add", es: "Crear y añadir", de: "Erstellen & hinzufügen", tl: "Gumawa at idagdag" },

    // Generator & Moods
    "Créer une playlist intelligente": { en: "Create a smart playlist", es: "Crear una playlist inteligente", de: "Intelligente Playlist erstellen", tl: "Gumawa ng matalinong playlist" },
    "Mode de génération": { en: "Generation mode", es: "Modo de generación", de: "Erstellungsmodus", tl: "Paraan ng pagbuo" },
    "Ambiance prédéfinie": { en: "Preset mood", es: "Ambiente predefinido", de: "Voreingestellte Stimmung", tl: "Nakahandang mood" },
    "Mode Radio (similarité acoustique)": { en: "Radio mode (acoustic similarity)", es: "Modo Radio (similitud acústica)", de: "Radio-Modus (akustische Ähnlichkeit)", tl: "Radio mode (pagkakatulad ng tunog)" },
    "Sur-mesure (filtres fins)": { en: "Custom (fine filters)", es: "A medida (filtros finos)", de: "Benutzerdefiniert (Feinfilter)", tl: "Pasadya (detalyadong filter)" },
    "Voyage musical (Trajet A → B)": { en: "Musical Journey (Path A → B)", es: "Viaje musical (Ruta A → B)", de: "Musikalische Reise (Weg A → B)", tl: "Paglalakbay sa Musika (Landas A → B)" },
    "Ambiance": { en: "Mood", es: "Ambiente", de: "Stimmung", tl: "Mood" },
    "Calme / Détente": { en: "Chill / Relax", es: "Calma / Relax", de: "Ruhig / Entspannung", tl: "Kalmado / Relax" },
    "Énergique / Dynamique / Sport": { en: "Energetic / Dynamic / Workout", es: "Enérgico / Dinámico / Deporte", de: "Energetisch / Dynamisch / Sport", tl: "Masigla / Dinamiko / Ehersisyo" },
    "Focus / Travail": { en: "Focus / Work", es: "Enfoque / Trabajo", de: "Fokus / Arbeit", tl: "Pokus / Trabaho" },
    "Soirée / Groovy / Dansant": { en: "Party / Groovy / Dance", es: "Fiesta / Groovy / Baile", de: "Party / Groovy / Tanzbar", tl: "Party / Groovy / Sayawan" },
    "Nocturne / Mélancolique": { en: "Nocturnal / Melancholic", es: "Nocturno / Melancólico", de: "Nächtlich / Melancholisch", tl: "Panggabi / Malungkot" },
    "Réveil en douceur (progressif)": { en: "Gentle Wake-up (progressive)", es: "Despertar suave (progresivo)", de: "Sanftes Aufwachen (progressiv)", tl: "Banayad na Paggising (unti-unti)" },
    "Acoustique / Organique": { en: "Acoustic / Organic", es: "Acústico / Orgánico", de: "Akustisch / Organisch", tl: "Akustiko / Organiko" },
    "Référence Radio": { en: "Radio seed", es: "Referencia de Radio", de: "Radio-Quelle", tl: "Basehan ng Radyo" },
    "Toutes mes playlists enregistrées": { en: "All my saved playlists", es: "Todas mis playlists guardadas", de: "Alle meine gespeicherten Playlists", tl: "Lahat ng aking naka-save na playlist" },
    "Une playlist précise": { en: "A specific playlist", es: "Una playlist específica", de: "Eine bestimmte Playlist", tl: "Isang partikular na playlist" },
    "Un artiste": { en: "An artist", es: "Un artista", de: "Ein Künstler", tl: "Isang artista" },
    "Un morceau": { en: "A track", es: "Una pista", de: "Ein Titel", tl: "Isang kanta" },
    "Playlist source": { en: "Source playlist", es: "Playlist de origen", de: "Quell-Playlist", tl: "Pinagmulang playlist" },
    "Artiste ou titre recherché": { en: "Artist or track query", es: "Artista o título buscado", de: "Gesuchter Künstler oder Titel", tl: "Hinahanap na artista o kanta" },
    "Objectif": { en: "Target", es: "Objetivo", de: "Ziel", tl: "Target" },
    "Durée (minutes)": { en: "Duration (minutes)", es: "Duración (minutos)", de: "Dauer (Minuten)", tl: "Tagal (minuto)" },
    "Nombre de titres": { en: "Number of tracks", es: "Número de pistas", de: "Anzahl Titel", tl: "Bilang ng kanta" },
    "Taille (Mo)": { en: "Size (MB)", es: "Tamaño (MB)", de: "Größe (MB)", tl: "Laki (MB)" },
    "Valeur cible": { en: "Target value", es: "Valor objetivo", de: "Zielwert", tl: "Target na halaga" },
    "Max titres / artiste (0 = illimité)": { en: "Max tracks / artist (0 = unlimited)", es: "Máx pistas / artista (0 = ilimitado)", de: "Max. Titel / Künstler (0 = unbegrenzt)", tl: "Max kanta / artista (0 = walang limitasyon)" },
    "Enchaînement": { en: "Track ordering", es: "Orden", de: "Reihenfolge", tl: "Pagkakasunod-sunod" },
    "Fluide (BPM + énergie + harmonie Camelot)": { en: "Smooth flow (BPM + energy + Camelot harmony)", es: "Fluido (BPM + energía + armonía Camelot)", de: "Fließend (BPM + Energie + Camelot-Harmonie)", tl: "Swabe (BPM + enerhiya + armonyang Camelot)" },
    "Montée en puissance": { en: "Ramp up (energy rise)", es: "Subida de intensidad", de: "Steigerung", tl: "Unti-unting paglakas" },
    "Descente calme": { en: "Cool down (energy drop)", es: "Bajada tranquila", de: "Ruhiger Ausklang", tl: "Unti-unting pagkalma" },
    "Pertinence pure": { en: "Pure relevance", es: "Relevancia pura", de: "Reine Relevanz", tl: "Purong pagkakatugma" },
    "Morceau de départ (A)": { en: "Start track (A)", es: "Pista inicial (A)", de: "Starttitel (A)", tl: "Panimulang kanta (A)" },
    "Rechercher le morceau A…": { en: "Search track A…", es: "Buscar pista A…", de: "Titel A suchen…", tl: "Hanapin ang kantang A…" },
    "Morceau d'arrivée (B)": { en: "End track (B)", es: "Pista final (B)", de: "Zieltitel (B)", tl: "Huling kanta (B)" },
    "Rechercher le morceau B…": { en: "Search track B…", es: "Buscar pista B…", de: "Titel B suchen…", tl: "Hanapin ang kantang B…" },
    "Nombre d'étapes (A → B)": { en: "Number of steps (A → B)", es: "Número de pasos (A → B)", de: "Anzahl Schritte (A → B)", tl: "Bilang ng hakbang (A → B)" },
    "Énergie min (0-1)": { en: "Min energy (0-1)", es: "Energía mín (0-1)", de: "Min. Energie (0–1)", tl: "Min enerhiya (0-1)" },
    "Énergie max (0-1)": { en: "Max energy (0-1)", es: "Energía máx (0-1)", de: "Max. Energie (0–1)", tl: "Max enerhiya (0-1)" },
    "Vocal min (0-1)": { en: "Min vocal (0-1)", es: "Vocal mín (0-1)", de: "Min. Gesang (0–1)", tl: "Min boses (0-1)" },
    "Vocal max (0-1)": { en: "Max vocal (0-1)", es: "Vocal máx (0-1)", de: "Max. Gesang (0–1)", tl: "Max boses (0-1)" },
    "Acoustique min (0-1)": { en: "Min acoustic (0-1)", es: "Acústica mín (0-1)", de: "Min. Akustik (0–1)", tl: "Min akustiko (0-1)" },
    "Mode tonal": { en: "Tonal mode", es: "Modo tonal", de: "Tonart-Modus", tl: "Modo ng tono" },
    "Tous": { en: "All", es: "Todos", de: "Alle", tl: "Lahat" },
    "Genre(s) (optionnel, séparés par virgule)": { en: "Genre(s) (optional, comma-separated)", es: "Género(s) (opcional, separados por coma)", de: "Genre(s) (optional, kommagetrennt)", tl: "Genre (opsyonal, pinaghihiwalay ng kuwit)" },
    "Année min": { en: "Min year", es: "Año mín", de: "Min. Jahr", tl: "Min taon" },
    "Année max": { en: "Max year", es: "Año máx", de: "Max. Jahr", tl: "Max taon" },
    "Exclure les titres déjà présents dans mes playlists enregistrées (idéal pour créer une compilation inédite)": { en: "Exclude tracks already in my saved playlists (great for fresh compilations)", es: "Excluir pistas ya presentes en mis playlists guardadas (ideal para recopilaciones inéditas)", de: "Titel aus meinen gespeicherten Playlists ausschließen (ideal für neue Zusammenstellungen)", tl: "Ibukod ang mga kantang nasa aking mga playlist na (mainam para sa bagong koleksyon)" },
    "Générer la playlist": { en: "Generate playlist", es: "Generar playlist", de: "Playlist generieren", tl: "Bumuo ng playlist" },
    "Aucun titre ne correspond à ces critères.": { en: "No tracks match these criteria.", es: "Ninguna pista coincide con estos criterios.", de: "Keine Titel entsprechen diesen Kriterien.", tl: "Walang kantang tumutugma sa mga pamantayang ito." },
    "▶ Écouter l'aperçu": { en: "▶ Play preview", es: "▶ Escuchar vista previa", de: "▶ Vorschau abspielen", tl: "▶ Pakinggan ang preview" },
    "Publique": { en: "Public", es: "Pública", de: "Öffentlich", tl: "Publiko" },
    "Enregistrer en base": { en: "Save to library", es: "Guardar en biblioteca", de: "Speichern", tl: "I-save sa aklatan" },
    "Nouvelle playlist": { en: "New playlist", es: "Nueva playlist", de: "Neue Playlist", tl: "Bagong playlist" },
    "Sélectionnez les morceaux A et B dans les suggestions.": { en: "Select tracks A and B from the suggestions.", es: "Selecciona las pistas A y B de las sugerencias.", de: "Wähle Titel A und B aus den Vorschlägen aus.", tl: "Piliin ang mga kantang A at B mula sa mga mungkahi." },
    "Aucun titre analysé trouvé": { en: "No analyzed track found", es: "No se encontró ninguna pista analizada", de: "Kein analysierter Titel gefunden", tl: "Walang nahanap na nasuring kanta" },

    // Player bar, Queue, Lyrics, Sleep timer
    "Morceau précédent (Shift+←)": { en: "Previous track (Shift+←)", es: "Pista anterior (Shift+←)", de: "Vorheriger Titel (Shift+←)", tl: "Nakaraang kanta (Shift+←)" },
    "Lecture / Pause (Espace)": { en: "Play / Pause (Space)", es: "Reproducir / Pausa (Espacio)", de: "Wiedergabe / Pause (Leertaste)", tl: "Patugtugin / I-pause (Space)" },
    "Morceau suivant (Shift+→)": { en: "Next track (Shift+→)", es: "Siguiente pista (Shift+→)", de: "Nächster Titel (Shift+→)", tl: "Susunod na kanta (Shift+→)" },
    "Lecture aléatoire dans la file": { en: "Shuffle queue", es: "Reproducción aleatoria", de: "Zufallswiedergabe", tl: "Balasahin ang pila" },
    "Radio infinie (Auto-DJ : enchaîne automatiquement des titres similaires)": { en: "Infinite Radio (Auto-DJ: automatically queues similar tracks)", es: "Radio infinita (Auto-DJ: encadena pistas similares automáticamente)", de: "Endlos-Radio (Auto-DJ: reiht automatisch ähnliche Titel an)", tl: "Walang hanggang Radyo (Auto-DJ: awtomatikong nagpapasunod ng katulad na kanta)" },
    "Ajouter / retirer des favoris": { en: "Add / remove favorite", es: "Añadir / quitar favorito", de: "Zu Favoriten hinzufügen / entfernen", tl: "Idagdag / alisin sa paborito" },
    "Épingler ce morceau sur le Mur des pépites": { en: "Pin this track to the Gems Wall", es: "Fijar esta pista en el Muro de joyas", de: "Diesen Titel an die Perlenwand pinnen", tl: "I-pin ang kantang ito sa Pader ng mga Hiyas" },
    "Ajouter ce morceau à une playlist": { en: "Add this track to a playlist", es: "Añadir esta pista a una playlist", de: "Diesen Titel zu einer Playlist hinzufügen", tl: "Idagdag ang kantang ito sa playlist" },
    "Télécharger ce morceau (MP3)": { en: "Download this track (MP3)", es: "Descargar esta pista (MP3)", de: "Diesen Titel herunterladen (MP3)", tl: "I-download ang kantang ito (MP3)" },
    "Partager ce morceau (lien direct ou lien invité)": { en: "Share this track (direct or guest link)", es: "Compartir esta pista (enlace directo o de invitado)", de: "Diesen Titel teilen (Direkt- oder Gast-Link)", tl: "Ibahagi ang kantang ito (direkta o link ng bisita)" },
    "Diffuser mon écoute en direct (les autres peuvent rejoindre sans modifier)": { en: "Broadcast my listening live (others can listen along)", es: "Emitir mi escucha en directo (otros pueden unirse sin modificar)", de: "Meine Wiedergabe live streamen (andere können nur mithören)", tl: "I-broadcast nang live ang pinapakinggan ko (makakasabay ang iba)" },
    "Arrêter ma diffusion en direct (votre lecture continue)": { en: "Stop my live broadcast (your playback continues)", es: "Detener mi emisión en directo (tu reproducción continúa)", de: "Meinen Live-Stream stoppen (deine Wiedergabe läuft weiter)", tl: "Ihinto ang aking live broadcast (magpapatuloy ang tugtog mo)" },
    "Diffuser vers vos enceintes Amazon Echo (Alexa)": { en: "Cast to your Amazon Echo speakers (Alexa)", es: "Enviar a tus altavoces Amazon Echo (Alexa)", de: "Auf Amazon Echo-Lautsprecher übertragen (Alexa)", tl: "I-cast sa iyong mga Amazon Echo speaker (Alexa)" },
    "Afficher les paroles": { en: "Show lyrics", es: "Mostrar letra", de: "Liedtext anzeigen", tl: "Ipakita ang lyrics" },
    "Égaliseur graphique & normalisation du volume (LUFS)": { en: "Graphic equalizer & loudness normalization (LUFS)", es: "Ecualizador gráfico y normalización de volumen (LUFS)", de: "Grafik-Equalizer & Lautstärke-Normalisierung (LUFS)", tl: "Equalizer at awtomatikong lakas ng tunog (LUFS)" },
    "Mode Plein Écran Soirée / TV (touche F)": { en: "Fullscreen Party / TV Mode (key F)", es: "Modo Pantalla Completa Fiesta / TV (tecla F)", de: "Vollbild Party-/TV-Modus (Taste F)", tl: "Fullscreen Party / TV Mode (pindutin ang F)" },
    "Afficher la file de lecture": { en: "Show playback queue", es: "Mostrar cola de reproducción", de: "Wiedergabeliste anzeigen", tl: "Ipakita ang pila ng tugtog" },
    "Fondu enchaîné & minuterie de sommeil": { en: "Crossfade & sleep timer", es: "Fundido encadenado y temporizador", de: "Überblendung & Sleep-Timer", tl: "Crossfade at sleep timer" },
    "Fondu enchaîné (Crossfade)": { en: "Crossfade", es: "Fundido encadenado (Crossfade)", de: "Überblendung (Crossfade)", tl: "Crossfade" },
    "Off": { en: "Off", es: "Off", de: "Aus", tl: "Off" },
    "Minuterie de sommeil": { en: "Sleep timer", es: "Temporizador de apagado", de: "Sleep-Timer", tl: "Sleep timer" },
    "Fin du titre": { en: "End of track", es: "Fin de pista", de: "Titelende", tl: "Katapusan ng kanta" },
    "Trouver des morceaux acoustiquement similaires": { en: "Find acoustically similar tracks", es: "Buscar pistas acústicamente similares", de: "Akustisch ähnliche Titel finden", tl: "Maghanap ng mga kantang katulad ang tunog" },
    "Fermer le lecteur": { en: "Close player", es: "Cerrar reproductor", de: "Player schließen", tl: "Isara ang player" },
    "Paroles": { en: "Lyrics", es: "Letra", de: "Liedtext", tl: "Lyrics" },
    "Rechercher à nouveau": { en: "Search again", es: "Buscar de nuevo", de: "Erneut suchen", tl: "Maghanap muli" },
    "Fermer": { en: "Close", es: "Cerrar", de: "Schließen", tl: "Isara" },
    "Lancez un morceau pour afficher ses paroles.": { en: "Play a track to display its lyrics.", es: "Reproduce una pista para ver su letra.", de: "Spiele einen Titel ab, um den Liedtext zu sehen.", tl: "Magpatugtog ng kanta upang makita ang lyrics nito." },
    "Recherche des paroles…": { en: "Searching lyrics…", es: "Buscando letra…", de: "Suche Liedtext…", tl: "Naghahanap ng lyrics…" },
    "Aucune parole trouvée dans les tags MP3 ni sur LRCLIB pour ce titre.": { en: "No lyrics found in MP3 tags or on LRCLIB for this track.", es: "No se encontró letra en las etiquetas MP3 ni en LRCLIB para esta pista.", de: "Kein Liedtext in MP3-Tags oder auf LRCLIB für diesen Titel gefunden.", tl: "Walang nahanap na lyrics sa mga MP3 tag o sa LRCLIB para sa kantang ito." },
    "Tags MP3 intégrés": { en: "Embedded MP3 tags", es: "Etiquetas MP3 integradas", de: "Eingebettete MP3-Tags", tl: "Naka-embed na MP3 tags" },
    "• synchronisées (cliquez une ligne pour sauter)": { en: "• synced (click a line to jump)", es: "• sincronizada (haz clic en una línea para saltar)", de: "• synchronisiert (Zeile anklicken zum Springen)", tl: "• naka-sync (i-click ang linya upang tumalon)" },
    "Glisser pour réordonner": { en: "Drag to reorder", es: "Arrastrar para reordenar", de: "Ziehen zum Sortieren", tl: "I-drag upang ayusin" },
    "Monter": { en: "Move up", es: "Subir", de: "Nach oben", tl: "Itaas" },
    "Descendre": { en: "Move down", es: "Bajar", de: "Nach unten", tl: "Ibaba" },
    "Retirer": { en: "Remove", es: "Quitar", de: "Entfernen", tl: "Alisin" },
    "🔀 Mélanger la suite": { en: "🔀 Shuffle upcoming", es: "🔀 Mezclar siguientes", de: "🔀 Kommende mischen", tl: "🔀 Balasahin ang kasunod" },
    "Mélanger les prochains titres": { en: "Shuffle upcoming tracks", es: "Mezclar las próximas pistas", de: "Nächste Titel mischen", tl: "Balasahin ang mga susunod na kanta" },
    "Nom de playlist…": { en: "Playlist name…", es: "Nombre de playlist…", de: "Playlist-Name…", tl: "Pangalan ng playlist…" },
    "Enregistrer en playlist": { en: "Save as playlist", es: "Guardar como playlist", de: "Als Playlist speichern", tl: "I-save bilang playlist" },
    "Vider": { en: "Clear", es: "Vaciar", de: "Leeren", tl: "Linisin" },
    "Glissez-déposez les lignes (⠿) ou utilisez ↑/↓ pour réordonner la file.": { en: "Drag and drop rows (⠿) or use ↑/↓ to reorder the queue.", es: "Arrastra y suelta las filas (⠿) o usa ↑/↓ para reordenar la cola.", de: "Zeilen (⠿) ziehen oder ↑/↓ nutzen, um die Warteschlange zu ordnen.", tl: "I-drag ang mga linya (⠿) o gamitin ang ↑/↓ upang ayusin ang pila." },
    "La file de lecture est vide.": { en: "The playback queue is empty.", es: "La cola de reproducción está vacía.", de: "Die Warteschlange ist leer.", tl: "Walang laman ang pila ng tugtog." },
    "File vide": { en: "Empty queue", es: "Cola vacía", de: "Leere Warteschlange", tl: "Walang laman ang pila" },
    "La file est vide.": { en: "The queue is empty.", es: "La cola está vacía.", de: "Die Warteschlange ist leer.", tl: "Walang laman ang pila." },
    "Titres à venir mélangés.": { en: "Upcoming tracks shuffled.", es: "Próximas pistas mezcladas.", de: "Kommende Titel gemischt.", tl: "Binalasa ang mga susunod na kanta." },
    "Indiquez un nom de playlist.": { en: "Please enter a playlist name.", es: "Indica un nombre de playlist.", de: "Bitte gib einen Playlist-Namen ein.", tl: "Maglagay ng pangalan ng playlist." },
    "Lecture aléatoire activée.": { en: "Shuffle enabled.", es: "Reproducción aleatoria activada.", de: "Zufallswiedergabe aktiviert.", tl: "Naka-on ang shuffle." },
    "Lecture aléatoire désactivée.": { en: "Shuffle disabled.", es: "Reproducción aleatoria desactivada.", de: "Zufallswiedergabe deaktiviert.", tl: "Naka-off ang shuffle." },
    "∞ Radio infinie (Auto-DJ) activée.": { en: "∞ Infinite Radio (Auto-DJ) enabled.", es: "∞ Radio infinita (Auto-DJ) activada.", de: "∞ Endlos-Radio (Auto-DJ) aktiviert.", tl: "∞ Naka-on ang Walang hanggang Radyo (Auto-DJ)." },
    "Radio infinie désactivée.": { en: "Infinite Radio disabled.", es: "Radio infinita desactivada.", de: "Endlos-Radio deaktiviert.", tl: "Naka-off ang Walang hanggang Radyo." },
    "🌙 fin": { en: "🌙 end", es: "🌙 fin", de: "🌙 Ende", tl: "🌙 dulo" },
    "Arrêt prévu à la fin du morceau en cours.": { en: "Scheduled to stop after current track.", es: "Parada programada al final de la pista actual.", de: "Stopp nach aktuellem Titel geplant.", tl: "Nakatakdang huminto pagkatapos ng kasalukuyang kanta." },
    "Minuterie désactivée.": { en: "Sleep timer disabled.", es: "Temporizador desactivado.", de: "Sleep-Timer deaktiviert.", tl: "Naka-off ang sleep timer." },
    "🌙 Arrêt programmé à la fin du morceau.": { en: "🌙 Stop scheduled at end of track.", es: "🌙 Parada programada al final de la pista.", de: "🌙 Stopp am Titelende programmiert.", tl: "🌙 Hihinto sa katapusan ng kanta." },
    "🌙 Minuterie de sommeil : lecture arrêtée à la fin du titre.": { en: "🌙 Sleep timer: playback stopped at end of track.", es: "🌙 Temporizador: reproducción detenida al final de la pista.", de: "🌙 Sleep-Timer: Wiedergabe am Titelende gestoppt.", tl: "🌙 Sleep timer: huminto ang tugtog sa katapusan ng kanta." },
    "🌙 Minuterie de sommeil terminée — bonne nuit !": { en: "🌙 Sleep timer finished — good night!", es: "🌙 Temporizador finalizado — ¡buenas noches!", de: "🌙 Sleep-Timer abgelaufen — gute Nacht!", tl: "🌙 Tapos na ang sleep timer — magandang gabi!" },
    "Fondu enchaîné désactivé.": { en: "Crossfade disabled.", es: "Fundido encadenado desactivado.", de: "Überblendung deaktiviert.", tl: "Naka-off ang crossfade." },
    "Aucun morceau en lecture": { en: "No track playing", es: "Ninguna pista en reproducción", de: "Kein Titel wird abgespielt", tl: "Walang tumutugtog na kanta" },

    // Party Mode
    "Plein écran navigateur": { en: "Browser fullscreen", es: "Pantalla completa del navegador", de: "Browser-Vollbild", tl: "Fullscreen ng browser" },
    "⛶ Plein écran": { en: "⛶ Fullscreen", es: "⛶ Pantalla completa", de: "⛶ Vollbild", tl: "⛶ Fullscreen" },
    "Quitter le mode Soirée (Échap)": { en: "Exit Party Mode (Esc)", es: "Salir del modo Fiesta (Esc)", de: "Party-Modus beenden (Esc)", tl: "Lumabas sa Party Mode (Esc)" },
    "✕ Fermer": { en: "✕ Close", es: "✕ Cerrar", de: "✕ Schließen", tl: "✕ Isara" },
    "Lancez d'abord un morceau pour ouvrir le mode Soirée.": { en: "Play a track first to open Party Mode.", es: "Reproduce primero una pista para abrir el modo Fiesta.", de: "Spiele zuerst einen Titel ab, um den Party-Modus zu öffnen.", tl: "Magpatugtog muna ng kanta upang buksan ang Party Mode." },

    // Listening Rooms
    "📻 Écoute commune": { en: "📻 Group Listening", es: "📻 Escucha compartida", de: "📻 Gemeinsam hören", tl: "📻 Sabayang Pakikinig" },
    "Salons synchronisés & diffusion en direct": { en: "Synced rooms & live broadcast", es: "Salas sincronizadas y emisión en directo", de: "Synchrone Räume & Live-Stream", tl: "Naka-sync na silid at live broadcast" },
    "Actualiser les salons": { en: "Refresh rooms", es: "Actualizar salas", de: "Räume aktualisieren", tl: "I-refresh ang mga silid" },
    "Fermer le panneau": { en: "Close panel", es: "Cerrar panel", de: "Seitenleiste schließen", tl: "Isara ang panel" },
    "Salon quitté — reprise de votre lecture personnelle.": { en: "Left room — resumed personal playback.", es: "Saliste de la sala — reanudada tu escucha personal.", de: "Raum verlassen — persönliche Wiedergabe fortgesetzt.", tl: "Umalis sa silid — nagpatuloy ang sarili mong tugtog." },
    "Ce salon est en diffusion seule : seul l'hôte peut modifier la file.": { en: "Broadcast-only room: only the host can edit the queue.", es: "Sala de solo emisión: solo el anfitrión puede modificar la cola.", de: "Nur-Senden-Raum: Nur der Host kann die Warteschlange ändern.", tl: "Broadcast-only ang silid na ito: ang host lang ang makakapagbago ng pila." },
    "Seul l'hôte peut réordonner la file de ce salon.": { en: "Only the host can reorder this room's queue.", es: "Solo el anfitrión puede reordenar la cola de esta sala.", de: "Nur der Host kann die Warteschlange neu ordnen.", tl: "Ang host lang ang makakapag-ayos ng pila sa silid na ito." },
    "Seul l'hôte peut vider la file de ce salon.": { en: "Only the host can clear this room's queue.", es: "Solo el anfitrión puede vaciar la cola de esta sala.", de: "Nur der Host kann die Warteschlange leeren.", tl: "Ang host lang ang makakapaglinis ng pila sa silid na ito." },
    "Piloté par l'hôte du salon.": { en: "Controlled by the room host.", es: "Controlado por el anfitrión de la sala.", de: "Vom Raum-Host gesteuert.", tl: "Kinokontrol ng host ng silid." },
    "Seul l'hôte peut retirer des titres de ce salon.": { en: "Only the host can remove tracks from this room.", es: "Solo el anfitrión puede quitar pistas de esta sala.", de: "Nur der Host kann Titel aus diesem Raum entfernen.", tl: "Ang host lang ang makakapag-alis ng kanta sa silid na ito." },
    "Lecture synchronisée avec le salon.": { en: "Playback synced with room.", es: "Reproducción sincronizada con la sala.", de: "Wiedergabe mit dem Raum synchronisiert.", tl: "Naka-sync ang tugtog sa silid." },
    "🔇 Son en attente — cliquez pour écouter en synchro": { en: "🔇 Audio waiting — click to listen in sync", es: "🔇 Audio en espera — haz clic para escuchar sincronizado", de: "🔇 Ton wartet — klicken zum synchronen Hören", tl: "🔇 Naghihintay ang tunog — i-click upang makinig nang sabay" },
    "🔊 Synchroniser": { en: "🔊 Sync", es: "🔊 Sincronizar", de: "🔊 Synchronisieren", tl: "🔊 I-sync" },
    "📡 Diffusion en direct (votre lecteur pilote)": { en: "📡 Live broadcast (your player controls)", es: "📡 Emisión en directo (tu reproductor controla)", de: "📡 Live-Stream (dein Player steuert)", tl: "📡 Live broadcast (ang player mo ang nagkokontrol)" },
    "Aucun message pour le moment. Dites bonjour ou envoyez une réaction !": { en: "No messages yet. Say hi or send a reaction!", es: "Sin mensajes todavía. ¡Saluda o envía una reacción!", de: "Noch keine Nachrichten. Sag Hallo oder sende eine Reaktion!", tl: "Wala pang mensahe. Bumati o magpadala ng reaksyon!" },
    "Aucun morceau en cours": { en: "No track playing", es: "Ninguna pista en reproducción", de: "Kein Titel aktiv", tl: "Walang tumutugtog" },
    "Aucun salon actif pour le moment.": { en: "No active rooms right now.", es: "No hay salas activas en este momento.", de: "Derzeit keine aktiven Räume.", tl: "Walang aktibong silid sa ngayon." },
    "📡 Mon écoute en direct (automatique)": { en: "📡 My live broadcast (automatic)", es: "📡 Mi emisión en directo (automática)", de: "📡 Mein Live-Stream (automatisch)", tl: "📡 Aking live broadcast (awtomatiko)" },
    "Créer un salon d'écoute": { en: "Create a listening room", es: "Crear una sala de escucha", de: "Hörraum erstellen", tl: "Gumawa ng silid ng pakikinig" },
    "Nom du salon": { en: "Room name", es: "Nombre de la sala", de: "Raumname", tl: "Pangalan ng silid" },
    "ex. Soirée salon, Pause café…": { en: "e.g. Lounge Night, Coffee Break…", es: "ej. Noche chill, Pausa café…", de: "z. B. Abendrunde, Kaffeepause…", tl: "hal. Gabi ng tugtugan, Kape muna…" },
    "Droits des participants": { en: "Participant permissions", es: "Permisos de los participantes", de: "Teilnehmerrechte", tl: "Mga pahintulot ng kalahok" },
    "📡 Diffusion seule — seul moi contrôle tout": { en: "📡 Broadcast only — only I control everything", es: "📡 Solo emisión — solo yo controlo todo", de: "📡 Nur Senden — nur ich steuere alles", tl: "📡 Broadcast lang — ako lang ang nagkokontrol" },
    "🎧 Mode DJ + Jukebox — je contrôle, les autres ajoutent": { en: "🎧 DJ + Jukebox — I control, others can add", es: "🎧 Modo DJ + Jukebox — yo controlo, otros añaden", de: "🎧 DJ + Jukebox — ich steuere, andere fügen hinzu", tl: "🎧 DJ + Jukebox — ako ang nagkokontrol, pwedeng magdagdag ang iba" },
    "🤝 Collaboratif ouvert — tout le monde contrôle": { en: "🤝 Open collaborative — everyone controls", es: "🤝 Colaborativo abierto — todos controlan", de: "🤝 Offen kollaborativ — alle steuern", tl: "🤝 Bukas na kolaboratibo — lahat ay makakakontrol" },
    "📻 Créer le salon": { en: "📻 Create room", es: "📻 Crear sala", de: "📻 Raum erstellen", tl: "📻 Gumawa ng silid" },
    "⏹ Arrêter ma diffusion": { en: "⏹ Stop broadcast", es: "⏹ Detener emisión", de: "⏹ Stream stoppen", tl: "⏹ Ihinto ang broadcast" },
    "Quitter": { en: "Leave", es: "Salir", de: "Verlassen", tl: "Umalis" },
    "Mode :": { en: "Mode:", es: "Modo:", de: "Modus:", tl: "Modo:" },
    "📡 Diffusion seule (lecture seule)": { en: "📡 Broadcast only (read-only)", es: "📡 Solo emisión (solo lectura)", de: "📡 Nur Senden (schreibgeschützt)", tl: "📡 Broadcast lang (pakikinig lang)" },
    "🎧 DJ + Jukebox (ajouts autorisés)": { en: "🎧 DJ + Jukebox (queue additions allowed)", es: "🎧 DJ + Jukebox (se permite añadir)", de: "🎧 DJ + Jukebox (Hinzufügen erlaubt)", tl: "🎧 DJ + Jukebox (pwedeng magdagdag)" },
    "🤝 Collaboratif ouvert": { en: "🤝 Open collaborative", es: "🤝 Colaborativo abierto", de: "🤝 Offen kollaborativ", tl: "🤝 Bukas na kolaboratibo" },
    "📡 En direct (lecture seule)": { en: "📡 Live (read-only)", es: "📡 En directo (solo lectura)", de: "📡 Live (nur hören)", tl: "📡 Live (pakikinig lang)" },
    "📡 Diffusion seule": { en: "📡 Broadcast only", es: "📡 Solo emisión", de: "📡 Nur Senden", tl: "📡 Broadcast lang" },
    "🎧 DJ + Jukebox": { en: "🎧 DJ + Jukebox", es: "🎧 DJ + Jukebox", de: "🎧 DJ + Jukebox", tl: "🎧 DJ + Jukebox" },
    "🤝 Collaboratif": { en: "🤝 Collaborative", es: "🤝 Colaborativo", de: "🤝 Kollaborativ", tl: "🤝 Kolaboratibo" },
    "⟳ Recaler": { en: "⟳ Resync", es: "⟳ Resincronizar", de: "⟳ Neu syncen", tl: "⟳ I-resync" },
    "Recaler sur l'hôte": { en: "Resync with host", es: "Resincronizar con el anfitrión", de: "Mit Host synchronisieren", tl: "I-resync sa host" },
    "Auditeurs connectés": { en: "Connected listeners", es: "Oyentes conectados", de: "Verbundene Zuhörer", tl: "Mga nakakonektang tagapakinig" },
    "💬 Chat": { en: "💬 Chat", es: "💬 Chat", de: "💬 Chat", tl: "💬 Chat" },
    "Écrire un message au salon…": { en: "Write a message to the room…", es: "Escribe un mensaje a la sala…", de: "Nachricht an den Raum schreiben…", tl: "Sumulat ng mensahe sa silid…" },
    "Envoyer": { en: "Send", es: "Enviar", de: "Senden", tl: "Ipadala" },
    "Lancer ce titre": { en: "Play this track", es: "Reproducir esta pista", de: "Diesen Titel starten", tl: "Patugtugin ang kantang ito" },
    "Copier le lien du salon": { en: "Copy room link", es: "Copiar enlace de la sala", de: "Raum-Link kopieren", tl: "Kopyahin ang link ng silid" },
    "Copier le lien d'invitation": { en: "Copy invite link", es: "Copiar enlace de invitación", de: "Einladungslink kopieren", tl: "Kopyahin ang link ng imbitasyon" },
    "Lancer ou rejoindre un Blind Test dans ce salon": { en: "Start or join a Blind Test in this room", es: "Iniciar o unirse a un Blind Test en esta sala", de: "Blindtest in diesem Raum starten oder beitreten", tl: "Magsimula o sumali sa Blind Test sa silid na ito" },
    "Fermer le salon pour tous": { en: "Close room for everyone", es: "Cerrar sala para todos", de: "Raum für alle schließen", tl: "Isara ang silid para sa lahat" },
    "Précédent": { en: "Previous", es: "Anterior", de: "Zurück", tl: "Nakaraan" },
    "Suivant": { en: "Next", es: "Siguiente", de: "Weiter", tl: "Susunod" },
    "📡 Réactiver ma diffusion": { en: "📡 Resume my broadcast", es: "📡 Reactivar mi emisión", de: "📡 Meinen Stream fortsetzen", tl: "📡 Ipagpatuloy ang broadcast ko" },
    "📡 Démarrer ma diffusion maintenant": { en: "📡 Start my broadcast now", es: "📡 Iniciar mi emisión ahora", de: "📡 Meinen Stream jetzt starten", tl: "📡 Simulan ang broadcast ko ngayon" },
    "📡 Diffusion en direct activée ! Les autres peuvent écouter sans rien modifier.": { en: "📡 Live broadcast enabled! Others can listen along.", es: "📡 ¡Emisión en directo activada! Otros pueden escuchar sin modificar.", de: "📡 Live-Stream aktiviert! Andere können nur mithören.", tl: "📡 Naka-on ang live broadcast! Makakasabay ang iba nang hindi binabago ang pila." },
    "📡 Diffusion en direct mise en pause pour cette session (cliquez sur 📡 pour la réactiver).": { en: "📡 Live broadcast paused for this session (click 📡 to resume).", es: "📡 Emisión en directo pausada para esta sesión (haz clic en 📡 para reactivar).", de: "📡 Live-Stream für diese Sitzung pausiert (auf 📡 klicken zum Fortsetzen).", tl: "📡 Naka-pause ang live broadcast para sa session na ito (i-click ang 📡 upang ituloy)." },
    "Fermer définitivement ce salon pour tous les participants ?": { en: "Permanently close this room for all participants?", es: "¿Cerrar definitivamente esta sala para todos los participantes?", de: "Diesen Raum dauerhaft für alle Teilnehmer schließen?", tl: "Permanenteng isara ang silid na ito para sa lahat ng kalahok?" },
    "Salon fermé.": { en: "Room closed.", es: "Sala cerrada.", de: "Raum geschlossen.", tl: "Isinara ang silid." },
    "Action refusée.": { en: "Action denied.", es: "Acción denegada.", de: "Aktion verweigert.", tl: "Tinanggihan ang aksyon." },
    "Mode du salon mis à jour.": { en: "Room mode updated.", es: "Modo de sala actualizado.", de: "Raummodus aktualisiert.", tl: "Na-update ang modo ng silid." },
    "Lecture seule : seul l'hôte peut modifier la file de ce salon.": { en: "Read-only: only the host can edit this room's queue.", es: "Solo lectura: solo el anfitrión puede modificar la cola.", de: "Schreibgeschützt: Nur der Host kann die Warteschlange ändern.", tl: "Pakikinig lang: ang host lang ang makakapagbago ng pila." },

    // Account, Admin, Users, Scanner, Play logs
    "Changer mon mot de passe": { en: "Change my password", es: "Cambiar mi contraseña", de: "Mein Passwort ändern", tl: "Palitan ang aking password" },
    "Mot de passe actuel": { en: "Current password", es: "Contraseña actual", de: "Aktuelles Passwort", tl: "Kasalukuyang password" },
    "Nouveau mot de passe (min. 4 car.)": { en: "New password (min. 4 chars)", es: "Nueva contraseña (mín. 4 car.)", de: "Neues Passwort (min. 4 Zeichen)", tl: "Bagong password (min. 4 karakter)" },
    "Confirmer": { en: "Confirm", es: "Confirmar", de: "Bestätigen", tl: "Kumpirmahin" },
    "Mettre à jour": { en: "Update", es: "Actualizar", de: "Aktualisieren", tl: "I-update" },
    "Les mots de passe ne correspondent pas.": { en: "Passwords do not match.", es: "Las contraseñas no coinciden.", de: "Passwörter stimmen nicht überein.", tl: "Hindi magkatugma ang mga password." },
    "Mot de passe mis à jour (Web & DSub).": { en: "Password updated (Web & DSub).", es: "Contraseña actualizada (Web y DSub).", de: "Passwort aktualisiert (Web & DSub).", tl: "Na-update ang password (Web at DSub)." },
    "Utilisateur": { en: "User", es: "Usuario", de: "Benutzer", tl: "User" },
    "Rôle": { en: "Role", es: "Rol", de: "Rolle", tl: "Tungkulin" },
    "Statut": { en: "Status", es: "Estado", de: "Status", tl: "Katayuan" },
    "Dernière connexion": { en: "Last login", es: "Última conexión", de: "Letzte Anmeldung", tl: "Huling pag-login" },
    "Actions": { en: "Actions", es: "Acciones", de: "Aktionen", tl: "Mga Aksyon" },
    "Actif": { en: "Active", es: "Activo", de: "Aktiv", tl: "Aktibo" },
    "Désactivé": { en: "Disabled", es: "Desactivado", de: "Deaktiviert", tl: "Naka-disable" },
    "Suppr.": { en: "Del.", es: "Elim.", de: "Lösch.", tl: "Alisin" },
    "Ajouter un utilisateur (Web + DSub)": { en: "Add user (Web + DSub)", es: "Añadir usuario (Web + DSub)", de: "Benutzer hinzufügen (Web + DSub)", tl: "Magdagdag ng user (Web + DSub)" },
    "Identifiant": { en: "Username", es: "Usuario", de: "Benutzername", tl: "Username" },
    "Nom affiché (opt.)": { en: "Display name (opt.)", es: "Nombre visible (opc.)", de: "Anzeigename (opt.)", tl: "Display name (ops.)" },
    "Créer": { en: "Create", es: "Crear", de: "Erstellen", tl: "Gumawa" },
    "Utilisateur créé.": { en: "User created.", es: "Usuario creado.", de: "Benutzer erstellt.", tl: "Nagawa na ang user." },
    "MP3 détectés sur disque": { en: "MP3s found on disk", es: "MP3 detectados en disco", de: "MP3s auf Festplatte erkannt", tl: "Mga MP3 na natuklasan sa disk" },
    "Scanner la bibliothèque": { en: "Scan library", es: "Escanear biblioteca", de: "Bibliothek scannen", tl: "I-scan ang aklatan" },
    "⟳ Scan rapide (tags & suppressions)": { en: "⟳ Quick scan (tags & removals)", es: "⟳ Escaneo rápido (etiquetas y borrados)", de: "⟳ Schnellscan (Tags & Löschungen)", tl: "⟳ Mabilisang scan (tags at binura)" },
    "Scan complet (+ analyse audio)": { en: "Full scan (+ audio analysis)", es: "Escaneo completo (+ análisis audio)", de: "Vollscan (+ Audioanalyse)", tl: "Buong scan (+ pagsusuri ng audio)" },
    "⟳ Scanner": { en: "⟳ Scan", es: "⟳ Escanear", de: "⟳ Scannen", tl: "⟳ I-scan" },
    "Prêt": { en: "Ready", es: "Listo", de: "Bereit", tl: "Handa" },
    "Erreur lors du scan": { en: "Scan error", es: "Error durante el escaneo", de: "Fehler beim Scannen", tl: "Error sa pag-scan" },
    "Qui a écouté quoi": { en: "Who listened to what", es: "Quién escuchó qué", de: "Wer hat was gehört", tl: "Sino ang nakinig sa ano" },
    "Filtrer artiste, titre, album, client…": { en: "Filter artist, title, album, client…", es: "Filtrar artista, título, álbum, cliente…", de: "Künstler, Titel, Album, Client filtern…", tl: "Salain ang artista, pamagat, album, client…" },
    "Tous les utilisateurs": { en: "All users", es: "Todos los usuarios", de: "Alle Benutzer", tl: "Lahat ng user" },
    "↻ Actualiser": { en: "↻ Refresh", es: "↻ Actualizar", de: "↻ Aktualisieren", tl: "↻ I-refresh" },
    "Aucune écoute enregistrée pour ce filtre.": { en: "No plays recorded for this filter.", es: "Ninguna reproducción registrada para este filtro.", de: "Keine Wiedergaben für diesen Filter gefunden.", tl: "Walang naitalang pakikinig para sa filter na ito." },
    "Date": { en: "Date", es: "Fecha", de: "Datum", tl: "Petsa" },
    "Source": { en: "Source", es: "Fuente", de: "Quelle", tl: "Pinagmulan" },

    // Stats / Wrapped
    "Mon Wrapped": { en: "My Wrapped", es: "Mi Resumen", de: "Mein Jahresrückblick", tl: "Aking Wrapped" },
    "Cette année": { en: "This year", es: "Este año", de: "Dieses Jahr", tl: "Ngayong taon" },
    "Depuis toujours": { en: "All time", es: "Desde siempre", de: "Gesamtzeit", tl: "Mula noon pa" },
    "Mes stats": { en: "My stats", es: "Mis estadísticas", de: "Meine Statistiken", tl: "Aking stats" },
    "Copier le lien vers Mes stats": { en: "Copy link to My Stats", es: "Copiar enlace a Mis estadísticas", de: "Link zu Meinen Statistiken kopieren", tl: "Kopyahin ang link sa Aking stats" },
    "Calcul de votre rétrospective d'écoute…": { en: "Computing your listening retrospective…", es: "Calculando tu retrospectiva de escucha…", de: "Berechne deinen Hör-Rückblick…", tl: "Kinakalkula ang buod ng iyong pakikinig…" },
    "Aucune écoute enregistrée sur cette période. Lancez quelques morceaux pour voir votre profil musical !": { en: "No plays recorded in this period. Play a few tracks to see your musical profile!", es: "Ninguna reproducción en este período. ¡Escucha algunas pistas para ver tu perfil musical!", de: "Keine Wiedergaben in diesem Zeitraum. Spiele ein paar Titel ab, um dein Profil zu sehen!", tl: "Walang naitalang pakikinig sa panahong ito. Magpatugtog ng ilang kanta upang makita ang iyong profile!" },
    "écoutes": { en: "plays", es: "reproducciones", de: "Wiedergaben", tl: "pakikinig" },
    "Écoutes": { en: "Plays", es: "Reproducciones", de: "Wiedergaben", tl: "Mga Pakikinig" },
    "Tempo moyen": { en: "Average tempo", es: "Tempo medio", de: "Ø Tempo", tl: "Karaniwang tempo" },
    "▶ Lire mon Top titres": { en: "▶ Play my Top tracks", es: "▶ Reproducir mis Top pistas", de: "▶ Meine Top-Titel abspielen", tl: "▶ Patugtugin ang aking Top kanta" },
    "Temps d'écoute": { en: "Listening time", es: "Tiempo de escucha", de: "Hörzeit", tl: "Oras ng pakikinig" },
    "Titres uniques": { en: "Unique tracks", es: "Pistas únicas", de: "Einzigartige Titel", tl: "Natatanging kanta" },
    "morceaux différents": { en: "different tracks", es: "pistas diferentes", de: "verschiedene Titel", tl: "magkakaibang kanta" },
    "Artistes uniques": { en: "Unique artists", es: "Artistas únicos", de: "Einzigartige Künstler", tl: "Natatanging artista" },
    "univers explorés": { en: "worlds explored", es: "universos explorados", de: "entdeckte Welten", tl: "mga mundong natuklasan" },
    "Profil acoustique personnel": { en: "Personal acoustic profile", es: "Perfil acústico personal", de: "Persönliches Akustikprofil", tl: "Personal na akustikong profile" },
    "Heures d'écoute (0h – 23h)": { en: "Listening hours (0h – 23h)", es: "Horas de escucha (0h – 23h)", de: "Hörzeiten (0–23 Uhr)", tl: "Mga oras ng pakikinig (0h – 23h)" },
    "Genres les plus écoutés": { en: "Most listened genres", es: "Géneros más escuchados", de: "Meistgehörte Genres", tl: "Pinakamadalas pakinggang genre" },
    "Top Artistes": { en: "Top Artists", es: "Top Artistas", de: "Top-Künstler", tl: "Top na Artista" },
    "Top Albums": { en: "Top Albums", es: "Top Álbumes", de: "Top-Alben", tl: "Top na Album" },
    "Top Titres": { en: "Top Tracks", es: "Top Pistas", de: "Top-Titel", tl: "Top na Kanta" },
    "Pas assez de titres analysés pour tracer le radar.": { en: "Not enough analyzed tracks to draw the radar.", es: "No hay suficientes pistas analizadas para dibujar el radar.", de: "Nicht genügend analysierte Titel für das Radar.", tl: "Hindi sapat ang nasuring kanta upang iguhit ang radar." },
    "Bibliothèque locale": { en: "Local library", es: "Biblioteca local", de: "Lokale Bibliothek", tl: "Lokal na aklatan" },

    // Smart Playlists Modal
    "Modifier la playlist dynamique ⚡": { en: "Edit smart playlist ⚡", es: "Editar playlist dinámica ⚡", de: "Dynamische Playlist bearbeiten ⚡", tl: "I-edit ang smart playlist ⚡" },
    "Nouvelle playlist dynamique ⚡": { en: "New smart playlist ⚡", es: "Nueva playlist dinámica ⚡", de: "Neue dynamische Playlist ⚡", tl: "Bagong smart playlist ⚡" },
    "Modèles :": { en: "Templates:", es: "Plantillas:", de: "Vorlagen:", tl: "Mga Template:" },
    "♥ Favoris énergiques": { en: "♥ Energetic favorites", es: "♥ Favoritos enérgicos", de: "♥ Energetische Favoriten", tl: "♥ Masiglang paborito" },
    "🌙 Calme du soir": { en: "🌙 Evening chill", es: "🌙 Calma nocturna", de: "🌙 Ruhiger Abend", tl: "🌙 Kalmadong gabi" },
    "🧭 Jamais écoutés": { en: "🧭 Never played", es: "🧭 Nunca escuchados", de: "🧭 Nie gehört", tl: "🧭 Hindi pa napapakinggan" },
    "🆕 Ajouts récents (30j)": { en: "🆕 Recent additions (30d)", es: "🆕 Recientes (30d)", de: "🆕 Neuzugänge (30T)", tl: "🆕 Kamakailang dagdag (30 araw)" },
    "Nom de la playlist": { en: "Playlist name", es: "Nombre de la playlist", de: "Playlist-Name", tl: "Pangalan ng playlist" },
    "Toute la bibliothèque": { en: "Entire library", es: "Toda la biblioteca", de: "Gesamte Bibliothek", tl: "Buong aklatan" },
    "Mes favoris ♥": { en: "My favorites ♥", es: "Mis favoritos ♥", de: "Meine Favoriten ♥", tl: "Aking mga paborito ♥" },
    "Jamais écoutés": { en: "Never played", es: "Nunca escuchados", de: "Nie gehört", tl: "Hindi pa napapakinggan" },
    "Ajouts récents": { en: "Recent additions", es: "Añadidos recientemente", de: "Neuzugänge", tl: "Kamakailang idinagdag" },
    "Ambiance acoustique": { en: "Acoustic mood", es: "Ambiente acústico", de: "Akustische Stimmung", tl: "Akustikong mood" },
    "Ambiance (si source = Ambiance)": { en: "Mood (if source = Mood)", es: "Ambiente (si fuente = Ambiente)", de: "Stimmung (wenn Quelle = Stimmung)", tl: "Mood (kung pinagmulan = Mood)" },
    "Derniers X jours (si Ajouts récents)": { en: "Last X days (if Recent)", es: "Últimos X días (si Recientes)", de: "Letzte X Tage (bei Neuzugängen)", tl: "Huling X araw (kung Kamakailan)" },
    "Genre(s) (optionnel, virgules)": { en: "Genre(s) (optional, commas)", es: "Género(s) (opcional, comas)", de: "Genre(s) (optional, Komma)", tl: "Genre (opsyonal, kuwit)" },
    "Fluide (acoustique + Camelot)": { en: "Smooth (acoustic + Camelot)", es: "Fluido (acústico + Camelot)", de: "Fließend (Akustik + Camelot)", tl: "Swabe (akustiko + Camelot)" },
    "Aléatoire": { en: "Random", es: "Aleatorio", de: "Zufällig", tl: "Random" },
    "Plus récents d'abord": { en: "Newest first", es: "Más recientes primero", de: "Neueste zuerst", tl: "Pinakabago muna" },
    "Max titres / artiste": { en: "Max tracks / artist", es: "Máx pistas / artista", de: "Max. Titel / Künstler", tl: "Max kanta / artista" },
    "Playlist publique": { en: "Public playlist", es: "Playlist pública", de: "Öffentliche Playlist", tl: "Pampublikong playlist" },
    "Annuler": { en: "Cancel", es: "Cancelar", de: "Abbrechen", tl: "Kanselahin" },
    "⚡ Enregistrer la playlist dynamique": { en: "⚡ Save smart playlist", es: "⚡ Guardar playlist dinámica", de: "⚡ Dynamische Playlist speichern", tl: "⚡ I-save ang smart playlist" },

    // Library Audit
    "Analyse de la bibliothèque en cours (doublons, pistes manquantes, pochettes, tags)…": { en: "Auditing library (duplicates, missing tracks, covers, tags)…", es: "Analizando biblioteca (duplicados, pistas faltantes, portadas, etiquetas)…", de: "Bibliothek wird geprüft (Duplikate, fehlende Titel, Cover, Tags)…", tl: "Sinusuri ang aklatan (mga doble, kulang na kanta, pabalat, tags)…" },
    "Aucun doublon évident détecté !": { en: "No obvious duplicates detected!", es: "¡No se detectaron duplicados evidentes!", de: "Keine offensichtlichen Duplikate gefunden!", tl: "Walang natuklasang dobleng kanta!" },
    "Présentes": { en: "Present", es: "Presentes", de: "Vorhanden", tl: "Nasa aklatan" },
    "Pistes manquantes": { en: "Missing tracks", es: "Pistas faltantes", de: "Fehlende Titel", tl: "Kulang na kanta" },
    "Ouvrir": { en: "Open", es: "Abrir", de: "Öffnen", tl: "Buksan" },
    "Aucun album incomplet détecté !": { en: "No incomplete albums detected!", es: "¡No se detectaron álbumes incompletos!", de: "Keine unvollständigen Alben gefunden!", tl: "Walang natuklasang kulang na album!" },
    "Tous les albums disposent d'une pochette !": { en: "All albums have a cover!", es: "¡Todos los álbumes tienen portada!", de: "Alle Alben haben ein Cover!", tl: "Lahat ng album ay may pabalat!" },
    "Sans artiste": { en: "Missing artist", es: "Sin artista", de: "Ohne Künstler", tl: "Walang artista" },
    "Sans album": { en: "Missing album", es: "Sin álbum", de: "Ohne Album", tl: "Walang album" },
    "Sans année": { en: "Missing year", es: "Sin año", de: "Ohne Jahr", tl: "Walang taon" },
    "Sans genre": { en: "Missing genre", es: "Sin género", de: "Ohne Genre", tl: "Walang genre" },
    "Manquants": { en: "Missing", es: "Faltantes", de: "Fehlend", tl: "Kulang" },
    "↻ Relancer": { en: "↻ Re-run", es: "↻ Relanzar", de: "↻ Neu starten", tl: "↻ Patakbuhin muli" },
    "Tags incomplets": { en: "Incomplete tags", es: "Etiquetas incompletas", de: "Unvollständige Tags", tl: "Kulang na tags" },

    // EQ & LUFS
    "🎛️ Égaliseur & Volume (LUFS)": { en: "🎛️ Equalizer & Loudness (LUFS)", es: "🎛️ Ecualizador y Volumen (LUFS)", de: "🎛️ Equalizer & Lautstärke (LUFS)", tl: "🎛️ Equalizer at Lakas (LUFS)" },
    "⚖️ Normalisation automatique du volume (ReplayGain / LUFS)": { en: "⚖️ Auto loudness normalization (ReplayGain / LUFS)", es: "⚖️ Normalización automática de volumen (ReplayGain / LUFS)", de: "⚖️ Automatische Lautstärkenormalisierung (ReplayGain / LUFS)", tl: "⚖️ Awtomatikong pagpantay ng lakas (ReplayGain / LUFS)" },
    "Normalise automatiquement le volume à -16 LUFS grâce à vos analyses audio (sans modifier les MP3).": { en: "Automatically normalizes volume to -16 LUFS using your audio analyses (without modifying MP3 files).", es: "Normaliza automáticamente el volumen a -16 LUFS usando tus análisis de audio (sin modificar los MP3).", de: "Normalisiert die Lautstärke automatisch auf -16 LUFS anhand deiner Audioanalysen (ohne MP3s zu ändern).", tl: "Awtomatikong ipinapantay ang lakas sa -16 LUFS gamit ang pagsusuri ng audio (nang hindi binabago ang MP3)." },
    "Activer l'égaliseur 6 bandes": { en: "Enable 6-band equalizer", es: "Activar ecualizador de 6 bandas", de: "6-Band-Equalizer aktivieren", tl: "I-enable ang 6-band equalizer" },
    "Neutre": { en: "Flat", es: "Plano", de: "Neutral", tl: "Flat" },
    "Nuit / Doux": { en: "Night / Soft", es: "Noche / Suave", de: "Nacht / Sanft", tl: "Gabi / Banayad" },

    // Surprise Album, Time Machine, Duo Mix, Gems Wall
    "Toutes les décennies": { en: "All decades", es: "Todas las décadas", de: "Alle Jahrzehnte", tl: "Lahat ng dekada" },
    "Jamais écouté": { en: "Never played", es: "Nunca escuchado", de: "Nie gehört", tl: "Hindi pa napakinggan" },
    "🎲 Tirer un album": { en: "🎲 Roll an album", es: "🎲 Sortear un álbum", de: "🎲 Album ziehen", tl: "🎲 Bumunot ng album" },
    "Tirage en cours…": { en: "Rolling…", es: "Sorteando…", de: "Auswahl läuft…", tl: "Bumubunot…" },
    "▶ Écouter l'album": { en: "▶ Play album", es: "▶ Escuchar álbum", de: "▶ Album anhören", tl: "▶ Patugtugin ang album" },
    "Ouvrir la fiche": { en: "Open album page", es: "Abrir ficha", de: "Album öffnen", tl: "Buksan ang pahina" },
    "🎲 Autre surprise": { en: "🎲 Another surprise", es: "🎲 Otra sorpresa", de: "🎲 Neue Überraschung", tl: "🎲 Isa pang sorpresa" },
    "Voyage dans le temps…": { en: "Traveling through time…", es: "Viajando en el tiempo…", de: "Zeitreise läuft…", tl: "Naglalakbay sa nakaraan…" },
    "⏳ Vos souvenirs d'écoute": { en: "⏳ Your listening memories", es: "⏳ Tus recuerdos musicales", de: "⏳ Deine Hörerinnerungen", tl: "⏳ Mga alaala ng iyong pakikinig" },
    "Explorez vos albums année par année :": { en: "Explore your albums year by year:", es: "Explora tus álbumes año por año:", de: "Entdecke deine Alben Jahr für Jahr:", tl: "Tuklasin ang iyong mga album taon-taon:" },
    "Aucune année disponible": { en: "No years available", es: "Sin años disponibles", de: "Kein Jahr verfügbar", tl: "Walang magagamit na taon" },
    "Aucun album pour cette année.": { en: "No albums for this year.", es: "Ningún álbum para este año.", de: "Keine Alben für dieses Jahr.", tl: "Walang album para sa taong ito." },
    "Le Mix Duo compare deux comptes utilisateurs. Connectez-vous en mode multi-utilisateurs pour en profiter.": { en: "Duo Mix compares two user accounts. Sign in with multiple users enabled to use it.", es: "Mix Dúo compara dos cuentas de usuario. Inicia sesión en modo multiusuario para usarlo.", de: "Duo-Mix vergleicht zwei Benutzerkonten. Melde dich im Mehrbenutzermodus an.", tl: "Ikinukumpara ng Mix Duo ang dalawang user account. Mag-sign in sa multi-user mode upang magamit ito." },
    "Chargement des profils musicaux…": { en: "Loading musical profiles…", es: "Cargando perfiles musicales…", de: "Musikprofile werden geladen…", tl: "Naglo-load ng mga profile ng musika…" },
    "Aucun autre utilisateur actif trouvé pour créer un Mix Duo.": { en: "No other active user found to create a Duo Mix.", es: "No se encontró otro usuario activo para crear un Mix Dúo.", de: "Kein anderer aktiver Benutzer für einen Duo-Mix gefunden.", tl: "Walang ibang aktibong user para gumawa ng Mix Duo." },
    "Comparer mes goûts avec :": { en: "Compare my tastes with:", es: "Comparar mis gustos con:", de: "Meinen Geschmack vergleichen mit:", tl: "Ikumpara ang aking panlasa kay:" },
    "▶ Écouter le Mix Duo": { en: "▶ Play Duo Mix", es: "▶ Escuchar Mix Dúo", de: "▶ Duo-Mix abspielen", tl: "▶ Patugtugin ang Mix Duo" },
    "💾 Enregistrer en playlist": { en: "💾 Save as playlist", es: "💾 Guardar como playlist", de: "💾 Als Playlist speichern", tl: "💾 I-save bilang playlist" },
    "Profils acoustiques comparés": { en: "Compared acoustic profiles", es: "Perfiles acústicos comparados", de: "Verglichene Akustikprofile", tl: "Magkahambing na akustikong profile" },
    "Deux univers complémentaires à fusionner": { en: "Two complementary worlds to blend", es: "Dos universos complementarios por fusionar", de: "Zwei komplementäre Musikwelten zum Mischen", tl: "Dalawang magkatugmang mundo ng musika" },
    "Pas encore d'artistes communs dans vos favoris/écoutes.": { en: "No shared artists in your favorites/plays yet.", es: "Aún no hay artistas comunes en vuestros favoritos/escuchas.", de: "Noch keine gemeinsamen Künstler in Favoriten/Wiedergaben.", tl: "Wala pang magkaparehong artista sa inyong mga paborito/pakikinig." },
    "Nom de la playlist Mix Duo :": { en: "Duo Mix playlist name:", es: "Nombre de la playlist Mix Dúo:", de: "Name der Duo-Mix-Playlist:", tl: "Pangalan ng Mix Duo playlist:" },
    "Mur des pépites 📌": { en: "Gems Wall 📌", es: "Muro de joyas 📌", de: "Perlenwand 📌", tl: "Pader ng mga Hiyas 📌" },
    "📌 Partager une pépite": { en: "📌 Share a gem", es: "📌 Compartir una joya", de: "📌 Eine Perle teilen", tl: "📌 Magbahagi ng hiyas" },
    "Votre petit mot pour les autres (optionnel)": { en: "Your note for others (optional)", es: "Tu nota para los demás (opcional)", de: "Deine Notiz für andere (optional)", tl: "Ang iyong mensahe para sa iba (opsyonal)" },
    "📌 Épingler sur le mur": { en: "📌 Pin to the wall", es: "📌 Fijar en el muro", de: "📌 An die Wand pinnen", tl: "📌 I-pin sa pader" },
    "📌 Pépite partagée sur le mur !": { en: "📌 Gem pinned to the wall!", es: "📌 ¡Joya fijada en el muro!", de: "📌 Perle an die Wand gepinnt!", tl: "📌 Na-pin na ang hiyas sa pader!" },
    "Retirer cette pépite du mur ?": { en: "Remove this gem from the wall?", es: "¿Quitar esta joya del muro?", de: "Diese Perle von der Wand entfernen?", tl: "Alisin ang hiyas na ito sa pader?" },
    "Aucune pépite épinglée pour le moment. Soyez le premier à partager un coup de cœur avec le bouton 📌 !": { en: "No gems pinned yet. Be the first to share a favorite with the 📌 button!", es: "Sin joyas fijadas aún. ¡Sé el primero en compartir una con el botón 📌!", de: "Noch keine Perlen angepinnt. Teile als Erster deinen Favoriten mit 📌!", tl: "Wala pang naka-pin na hiyas. Mauna kang magbahagi ng paborito gamit ang 📌!" },

    // Sharing & Offline PWA
    "🔗 Partager ce morceau": { en: "🔗 Share this track", es: "🔗 Compartir esta pista", de: "🔗 Diesen Titel teilen", tl: "🔗 Ibahagi ang kantang ito" },
    "🌐 Lien invité (sans compte)": { en: "🌐 Guest link (no account)", es: "🌐 Enlace invitado (sin cuenta)", de: "🌐 Gast-Link (ohne Konto)", tl: "🌐 Link ng bisita (walang account)" },
    "Permet à n'importe qui d'écouter uniquement ce morceau dans le navigateur, sans compte zikPR.": { en: "Lets anyone play only this track in their browser, without a zikPR account.", es: "Permite a cualquiera escuchar solo esta pista en el navegador, sin cuenta zikPR.", de: "Ermöglicht jedem, nur diesen Titel im Browser ohne zikPR-Konto anzuhören.", tl: "Hinahayaan ang sinuman na pakinggan lamang ang kantang ito sa browser nang walang zikPR account." },
    "Expire dans 24 h": { en: "Expires in 24 h", es: "Caduca en 24 h", de: "Läuft in 24 Std. ab", tl: "Mag-e-expire sa 24 oras" },
    "Expire dans 7 jours": { en: "Expires in 7 days", es: "Caduca en 7 días", de: "Läuft in 7 Tagen ab", tl: "Mag-e-expire sa 7 araw" },
    "Expire dans 30 jours": { en: "Expires in 30 days", es: "Caduca en 30 días", de: "Läuft in 30 Tagen ab", tl: "Mag-e-expire sa 30 araw" },
    "Sans expiration": { en: "No expiration", es: "Sin caducidad", de: "Kein Ablaufdatum", tl: "Walang expiration" },
    "🌐 Créer & copier le lien invité": { en: "🌐 Create & copy guest link", es: "🌐 Crear y copiar enlace invitado", de: "🌐 Gast-Link erstellen & kopieren", tl: "🌐 Gumawa at kopyahin ang link ng bisita" },
    "📋 Copier": { en: "📋 Copy", es: "📋 Copiar", de: "📋 Kopieren", tl: "📋 Kopyahin" },
    "🔗 Lien direct (membres zikPR)": { en: "🔗 Direct link (zikPR members)", es: "🔗 Enlace directo (miembros zikPR)", de: "🔗 Direktlink (zikPR-Mitglieder)", tl: "🔗 Direktang link (mga miyembro ng zikPR)" },
    "Ouvre directement ce morceau dans zikPR (nécessite un compte connecté).": { en: "Opens this track directly in zikPR (requires a signed-in account).", es: "Abre esta pista directamente en zikPR (requiere iniciar sesión).", de: "Öffnet diesen Titel direkt in zikPR (Anmeldung erforderlich).", tl: "Direktang bubuksan ang kantang ito sa zikPR (kailangan naka-sign in)." },
    "🔗 Copier": { en: "🔗 Copy", es: "🔗 Copiar", de: "🔗 Kopieren", tl: "🔗 Kopyahin" },
    "🌐 Lien invité copié dans le presse-papiers !": { en: "🌐 Guest link copied to clipboard!", es: "🌐 ¡Enlace invitado copiado al portapapeles!", de: "🌐 Gast-Link in die Zwischenablage kopiert!", tl: "🌐 Nakopya na ang link ng bisita sa clipboard!" },
    "🌐 Lien invité créé !": { en: "🌐 Guest link created!", es: "🌐 ¡Enlace invitado creado!", de: "🌐 Gast-Link erstellt!", tl: "🌐 Nagawa na ang link ng bisita!" },
    "🔗 Lien invité copié !": { en: "🔗 Guest link copied!", es: "🔗 ¡Enlace invitado copiado!", de: "🔗 Gast-Link kopiert!", tl: "🔗 Nakopya na ang link ng bisita!" },
    "Lien copié !": { en: "Link copied!", es: "¡Enlace copiado!", de: "Link kopiert!", tl: "Nakopya ang link!" },
    "Copiez ce lien :": { en: "Copy this link:", es: "Copia este enlace:", de: "Diesen Link kopieren:", tl: "Kopyahin ang link na ito:" },
    "Copiez ce lien invité :": { en: "Copy this guest link:", es: "Copia este enlace invitado:", de: "Diesen Gast-Link kopieren:", tl: "Kopyahin ang link ng bisitang ito:" },
    "Chargement de vos liens partagés…": { en: "Loading your shared links…", es: "Cargando tus enlaces compartidos…", de: "Lade deine Freigabelinks…", tl: "Naglo-load ng iyong mga ibinahaging link…" },
    "Expiré": { en: "Expired", es: "Caducado", de: "Abgelaufen", tl: "Nag-expire na" },
    "Illimité": { en: "Unlimited", es: "Ilimitado", de: "Unbegrenzt", tl: "Walang limitasyon" },
    "Révoquer": { en: "Revoke", es: "Revocar", de: "Widerrufen", tl: "Bawiin" },
    "Aucun lien invité actif. Utilisez le bouton « 🌐 Invité » ou « 🔗 » sur un morceau, un album ou une playlist.": { en: "No active guest links. Use the « 🌐 Guest » or « 🔗 » button on a track, album, or playlist.", es: "Sin enlaces invitados activos. Usa « 🌐 Invitado » o « 🔗 » en una pista, álbum o playlist.", de: "Keine aktiven Gast-Links. Nutze « 🌐 Gast-Link » oder « 🔗 » bei einem Titel, Album oder einer Playlist.", tl: "Walang aktibong link ng bisita. Gamitin ang « 🌐 Bisita » o « 🔗 » sa kanta, album, o playlist." },
    "Ces liens permettent d'écouter uniquement le morceau, l'album ou la playlist partagée, sans avoir besoin de compte.": { en: "These links let guests listen only to the shared track, album, or playlist without an account.", es: "Estos enlaces permiten escuchar solo la pista, álbum o playlist compartida sin cuenta.", de: "Mit diesen Links können Gäste nur den geteilten Titel, das Album oder die Playlist ohne Konto anhören.", tl: "Hinahayaan ng mga link na ito na pakinggan lang ang ibinahaging kanta, album, o playlist nang walang account." },
    "Contenu": { en: "Content", es: "Contenido", de: "Inhalt", tl: "Nilalaman" },
    "Vues": { en: "Views", es: "Vistas", de: "Aufrufe", tl: "Mga Tingin" },
    "Expiration": { en: "Expiration", es: "Caducidad", de: "Ablauf", tl: "Expiration" },
    "Révoquer ce lien invité ? Il cessera immédiatement de fonctionner.": { en: "Revoke this guest link? It will stop working immediately.", es: "¿Revocar este enlace invitado? Dejará de funcionar de inmediato.", de: "Diesen Gast-Link widerrufen? Er funktioniert sofort nicht mehr.", tl: "Bawiin ang link ng bisitang ito? Agad itong titigil sa paggana." },
    "Lien invité révoqué.": { en: "Guest link revoked.", es: "Enlace invitado revocado.", de: "Gast-Link widerrufen.", tl: "Binawi ang link ng bisita." },
    "Le cache hors-ligne nécessite un contexte HTTPS (PWA).": { en: "Offline caching requires HTTPS (PWA).", es: "La caché sin conexión requiere HTTPS (PWA).", de: "Offline-Cache erfordert HTTPS (PWA).", tl: "Kinakailangan ng offline cache ang HTTPS (PWA)." },
    "Aucun album ni playlist en cache hors-ligne sur cet appareil.": { en: "No albums or playlists cached offline on this device.", es: "Ningún álbum ni playlist en caché sin conexión en este dispositivo.", de: "Keine Alben oder Playlists offline auf diesem Gerät gespeichert.", tl: "Walang album o playlist na naka-save offline sa device na ito." },
    "Retirer du cache": { en: "Remove from cache", es: "Quitar de caché", de: "Aus Cache entfernen", tl: "Alisin sa cache" },

    // Blind Test
    "Source des morceaux": { en: "Track source", es: "Fuente de pistas", de: "Titelquelle", tl: "Pinagmulan ng mga kanta" },
    "Une playlist": { en: "A playlist", es: "Una playlist", de: "Eine Playlist", tl: "Isang playlist" },
    "Playlist": { en: "Playlist", es: "Playlist", de: "Playlist", tl: "Playlist" },
    "Genre (optionnel)": { en: "Genre (optional)", es: "Género (opcional)", de: "Genre (optional)", tl: "Genre (opsyonal)" },
    "Décennie (optionnel)": { en: "Decade (optional)", es: "Década (opcional)", de: "Jahrzehnt (optional)", tl: "Dekada (opsyonal)" },
    "Toutes": { en: "All", es: "Todas", de: "Alle", tl: "Lahat" },
    "Nombre de manches": { en: "Number of rounds", es: "Número de rondas", de: "Anzahl Runden", tl: "Bilang ng round" },
    "5 manches": { en: "5 rounds", es: "5 rondas", de: "5 Runden", tl: "5 round" },
    "10 manches": { en: "10 rounds", es: "10 rondas", de: "10 Runden", tl: "10 round" },
    "15 manches": { en: "15 rounds", es: "15 rondas", de: "15 Runden", tl: "15 round" },
    "Durée par extrait": { en: "Clip duration", es: "Duración por clip", de: "Ausschnittdauer", tl: "Tagal ng clip" },
    "20 secondes": { en: "20 seconds", es: "20 segundos", de: "20 Sekunden", tl: "20 segundo" },
    "25 secondes": { en: "25 seconds", es: "25 segundos", de: "25 Sekunden", tl: "25 segundo" },
    "35 secondes": { en: "35 seconds", es: "35 segundos", de: "35 Sekunden", tl: "35 segundo" },
    "🎯 Lancer le Blind Test": { en: "🎯 Start Blind Test", es: "🎯 Iniciar Blind Test", de: "🎯 Blindtest starten", tl: "🎯 Simulan ang Blind Test" },
    "🏆 Blind Test terminé !": { en: "🏆 Blind Test finished!", es: "🏆 ¡Blind Test terminado!", de: "🏆 Blindtest beendet!", tl: "🏆 Tapos na ang Blind Test!" },
    "Récapitulatif des morceaux :": { en: "Track recap:", es: "Resumen de pistas:", de: "Titelübersicht:", tl: "Buod ng mga kanta:" },
    "🎯 Rejouer": { en: "🎯 Play again", es: "🎯 Jugar de nuevo", de: "🎯 Nochmal spielen", tl: "🎯 Maglaro muli" },
    "🔊 Son": { en: "🔊 Audio", es: "🔊 Sonido", de: "🔊 Ton", tl: "🔊 Tunog" },
    "Relancer le son": { en: "Restart audio", es: "Reiniciar sonido", de: "Ton neu starten", tl: "I-restart ang tunog" },
    "Écoutez et devinez l'artiste et le titre !": { en: "Listen and guess the artist and title!", es: "¡Escucha y adivina el artista y el título!", de: "Hör zu und rate Künstler und Titel!", tl: "Makinig at hulaan ang artista at pamagat!" },
    "Valider": { en: "Submit", es: "Enviar", de: "Absenden", tl: "Isumite" },
    "👀 Révéler la réponse": { en: "👀 Reveal answer", es: "👀 Revelar respuesta", de: "👀 Antwort zeigen", tl: "👀 Ipakita ang sagot" },
    "Réponse": { en: "Answer", es: "Respuesta", de: "Antwort", tl: "Sagot" },
    "En attente de la manche suivante…": { en: "Waiting for the next round…", es: "Esperando la siguiente ronda…", de: "Warte auf die nächste Runde…", tl: "Naghihintay sa susunod na round…" },
    "Pas tout à fait, réessayez !": { en: "Not quite, try again!", es: "¡No del todo, inténtalo de nuevo!", de: "Nicht ganz, versuch es nochmal!", tl: "Hindi pa tama, subukan muli!" },
    "✓ Artiste trouvé": { en: "✓ Artist found", es: "✓ Artista acertado", de: "✓ Künstler erraten", tl: "✓ Nahulaan ang artista" },
    "? Artiste": { en: "? Artist", es: "? Artista", de: "? Künstler", tl: "? Artista" },
    "✓ Titre trouvé": { en: "✓ Title found", es: "✓ Título acertado", de: "✓ Titel erraten", tl: "✓ Nahulaan ang pamagat" },
    "? Titre": { en: "? Title", es: "? Título", de: "? Titel", tl: "? Pamagat" },
    "Manche suivante →": { en: "Next round →", es: "Siguiente ronda →", de: "Nächste Runde →", tl: "Susunod na round →" },
    "Voir le podium 🏆": { en: "View podium 🏆", es: "Ver podio 🏆", de: "Siegerpodest 🏆", tl: "Tingnan ang podium 🏆" },

    // Alexa Modal
    "Chargement de l'état Alexa…": { en: "Loading Alexa status…", es: "Cargando estado de Alexa…", de: "Alexa-Status wird geladen…", tl: "Naglo-load ng katayuan ng Alexa…" },
    "🔊 Diffuser vers Amazon Echo": { en: "🔊 Cast to Amazon Echo", es: "🔊 Enviar a Amazon Echo", de: "🔊 Auf Amazon Echo streamen", tl: "🔊 I-cast sa Amazon Echo" },
    "Sélection prête à envoyer": { en: "Selection ready to send", es: "Selección lista para enviar", de: "Auswahl bereit zum Senden", tl: "Handa nang ipadala ang napili" },
    "Uniquement le titre en cours": { en: "Current track only", es: "Solo la pista actual", de: "Nur aktueller Titel", tl: "Kasalukuyang kanta lamang" },
    "Envoyer uniquement le morceau actuel": { en: "Send only the current track", es: "Enviar solo la pista actual", de: "Nur aktuellen Titel senden", tl: "Ipadala lamang ang kasalukuyang kanta" },
    "Déjà lancée": { en: "Already played", es: "Ya reproducida", de: "Bereits gestartet", tl: "Napatugtog na" },
    "Prête à lancer": { en: "Ready to play", es: "Lista para reproducir", de: "Bereit zum Starten", tl: "Handa nang patugtugin" },
    "Echo récents": { en: "Recent Echo devices", es: "Dispositivos Echo recientes", de: "Letzte Echo-Geräte", tl: "Kamakailang mga Echo" },
    "En veille": { en: "Idle", es: "En espera", de: "Inaktiv", tl: "Naka-standby" },
    "Tester": { en: "Test", es: "Probar", de: "Testen", tl: "Subukan" },
    "Tester ce webhook": { en: "Test this webhook", es: "Probar este webhook", de: "Diesen Webhook testen", tl: "Subukan ang webhook na ito" },
    "Supprimer cette enceinte": { en: "Delete this speaker", es: "Eliminar este altavoz", de: "Diesen Lautsprecher löschen", tl: "Tanggalin ang speaker na ito" },
    "Nom (ex. Echo Salon, Partout…)": { en: "Name (e.g. Living Room Echo, Everywhere…)", es: "Nombre (ej. Echo Salón, Todo…)", de: "Name (z. B. Echo Wohnzimmer, Überall…)", tl: "Pangalan (hal. Echo Sala, Lahat…)" },
    "URL Webhook Voice Monkey ou Home Assistant (https://…)": { en: "Voice Monkey or Home Assistant webhook URL (https://…)", es: "URL Webhook Voice Monkey o Home Assistant (https://…)", de: "Voice Monkey oder Home Assistant Webhook-URL (https://…)", tl: "URL Webhook ng Voice Monkey o Home Assistant (https://…)" },
    "Corps JSON optionnel (pour POST Home Assistant, ex. {})": { en: "Optional JSON body (for Home Assistant POST, e.g. {})", es: "Cuerpo JSON opcional (para POST Home Assistant, ej. {})", de: "Optionaler JSON-Body (für Home Assistant POST, z. B. {})", tl: "Opsyonal na JSON body (para sa POST Home Assistant, hal. {})" },
    "+ Ajouter l'enceinte": { en: "+ Add speaker", es: "+ Añadir altavoz", de: "+ Lautsprecher hinzufügen", tl: "+ Idagdag ang speaker" },
    "Enceinte Echo enregistrée !": { en: "Echo speaker saved!", es: "¡Altavoz Echo guardado!", de: "Echo-Lautsprecher gespeichert!", tl: "Nai-save ang Echo speaker!" },
    "Sélection prête pour Alexa !": { en: "Selection ready for Alexa!", es: "¡Selección lista para Alexa!", de: "Auswahl bereit für Alexa!", tl: "Handa na ang napili para sa Alexa!" },
    "Supprimer cette enceinte Echo ?": { en: "Delete this Echo speaker?", es: "¿Eliminar este altavoz Echo?", de: "Diesen Echo-Lautsprecher löschen?", tl: "Tanggalin ang Echo speaker na ito?" },
    "Enceinte supprimée.": { en: "Speaker deleted.", es: "Altavoz eliminado.", de: "Lautsprecher gelöscht.", tl: "Tinanggal ang speaker." },
    "📤 Préparer pour Alexa": { en: "📤 Stage for Alexa", es: "📤 Preparar para Alexa", de: "📤 Für Alexa vorbereiten", tl: "📤 Ihanda para sa Alexa" },
    "Sélection": { en: "Selection", es: "Selección", de: "Auswahl", tl: "Napili" },
    "Enceintes Echo (démarrage 1 clic sans parler)": { en: "Echo speakers (1-click voice-free start)", es: "Altavoces Echo (inicio en 1 clic sin hablar)", de: "Echo-Lautsprecher (1-Klick-Start ohne Sprache)", tl: "Mga Echo speaker (1-click na simula nang hindi nagsasalita)" },
    "Jamais": { en: "Never", es: "Nunca", de: "Nie", tl: "Kailanman" },
    "Mise à jour automatique": { en: "Auto-updated", es: "Actualización automática", de: "Automatisch aktualisiert", tl: "Awtomatikong ina-update" },
    "Aucune enceinte configurée. Ajoutez un webhook": { en: "No speakers configured. Add a", es: "Ningún altavoz configurado. Añade un webhook", de: "Kein Lautsprecher konfiguriert. Füge unten einen", tl: "Walang naka-set na speaker. Magdagdag ng" },
    "(gratuit) ou": { en: "(free) or", es: "(gratis) o", de: "(kostenlos) oder", tl: "(libre) o" },
    "ci-dessous pour démarrer vos Echo en 1 clic sans parler.": { en: "webhook below to start your Echo in 1 click without speaking.", es: "abajo para iniciar tus Echo en 1 clic sin hablar.", de: "Webhook hinzu, um Echo per 1-Klick ohne Sprache zu starten.", tl: "webhook sa ibaba upang patugtugin ang Echo sa 1 click nang hindi nagsasalita." },
    "Astuce Voice Monkey : créez un déclencheur → Routine Alexa avec action personnalisée": { en: "Voice Monkey tip: create a trigger → Alexa Routine with custom action", es: "Consejo Voice Monkey: crea un disparador → Rutina Alexa con acción personalizada", de: "Voice-Monkey-Tipp: Trigger erstellen → Alexa-Routine mit benutzerdefinierter Aktion", tl: "Tip sa Voice Monkey: gumawa ng trigger → Alexa Routine na may custom action" },
    "sur l'Echo choisi.": { en: "on the chosen Echo.", es: "en el Echo elegido.", de: "auf dem gewählten Echo.", tl: "sa napiling Echo." },
    // Community Activity & User Stats
    "Chargement de l'activité et des statistiques…": { en: "Loading activity and statistics…", es: "Cargando actividad y estadísticas…", de: "Lade Aktivitäten und Statistiken…", tl: "Nilo-load ang aktibidad at istatistika…" },
    "🎧 Écoutes & Statistiques des utilisateurs": { en: "🎧 Listening Activity & User Stats", es: "🎧 Escuchas y Estadísticas de usuarios", de: "🎧 Höraktivität & Nutzerstatistiken", tl: "🎧 Mga Pinakinggan at Stats ng User" },
    "Écoutes totales": { en: "Total plays", es: "Escuchas totales", de: "Wiedergaben gesamt", tl: "Kabuuang tugtog" },
    "sur la période": { en: "for this period", es: "en este periodo", de: "im Zeitraum", tl: "sa panahong ito" },
    "Utilisateurs actifs": { en: "Active users", es: "Usuarios activos", de: "Aktive Nutzer", tl: "Aktibong mga user" },
    "auditeurs sur la période": { en: "listeners in period", es: "oyentes en el periodo", de: "Hörer im Zeitraum", tl: "tagapakinig sa panahong ito" },
    "Comparatif par utilisateur": { en: "Comparison by user", es: "Comparativa por usuario", de: "Vergleich nach Nutzer", tl: "Paghahambing bawat user" },
    "Top titres de la communauté": { en: "Community top tracks", es: "Top pistas de la comunidad", de: "Top-Titel der Community", tl: "Top kanta ng komunidad" },
    "Statistiques par utilisateur": { en: "Statistics per user", es: "Estadísticas por usuario", de: "Statistiken pro Nutzer", tl: "Istatistika bawat user" },
    "Aucune écoute sur cette période.": { en: "No plays during this period.", es: "Sin escuchas en este periodo.", de: "Keine Wiedergaben in diesem Zeitraum.", tl: "Walang pinakinggan sa panahong ito." },
    "Aucun titre écouté sur cette période.": { en: "No tracks played during this period.", es: "Ninguna pista escuchada en este periodo.", de: "Keine Titel in diesem Zeitraum abgespielt.", tl: "Walang kantang pinatugtog sa panahong ito." },
    "Aucune écoute enregistrée.": { en: "No plays recorded.", es: "Ninguna escucha registrada.", de: "Keine Wiedergaben erfasst.", tl: "Walang naitalang tugtog." },
    "Aucun utilisateur enregistré.": { en: "No registered users.", es: "Ningún usuario registrado.", de: "Keine registrierten Nutzer.", tl: "Walang nakarehistrong user." },
    "Top artistes :": { en: "Top artists:", es: "Top artistas:", de: "Top-Künstler:", tl: "Top artista:" },
    "🔍 Voir ses écoutes": { en: "🔍 View plays", es: "🔍 Ver sus escuchas", de: "🔍 Hörverlauf ansehen", tl: "🔍 Tingnan ang pinakinggan" },
    "✓ Filtre actif": { en: "✓ Filter active", es: "✓ Filtro activo", de: "✓ Filter aktiv", tl: "✓ Aktibong filter" },
    "✨ Profil détaillé": { en: "✨ Detailed profile", es: "✨ Perfil detallado", de: "✨ Detailprofil", tl: "✨ Detalyadong profile" },
    "✕ Tous les utilisateurs": { en: "✕ All users", es: "✕ Todos los usuarios", de: "✕ Alle Nutzer", tl: "✕ Lahat ng user" },
    "Filtrer par cet utilisateur": { en: "Filter by this user", es: "Filtrar por este usuario", de: "Nach diesem Nutzer filtern", tl: "I-filter ayon sa user na ito" },
    "Calcul du profil d'écoute…": { en: "Computing listening profile…", es: "Calculando perfil de escucha…", de: "Berechne Hörprofil…", tl: "Kinakalkula ang profile ng pakikinig…" },
    "✨ Profil d'écoute :": { en: "✨ Listening profile:", es: "✨ Perfil de escucha:", de: "✨ Hörprofil:", tl: "✨ Profile ng pakikinig:" },
    "▶ Lire son Top titres": { en: "▶ Play their Top tracks", es: "▶ Reproducir su Top pistas", de: "▶ Top-Titel abspielen", tl: "▶ Patugtugin ang Top kanta" },
    "Profil acoustique": { en: "Acoustic profile", es: "Perfil acústico", de: "Akustikprofil", tl: "Akustikong profile" },
    "Aucune écoute enregistrée sur cette période.": { en: "No plays recorded for this period.", es: "Sin escuchas registradas en este periodo.", de: "Keine Wiedergaben für diesen Zeitraum.", tl: "Walang naitalang pakikinig sa panahong ito." },
    "Actualiser": { en: "Refresh", es: "Actualizar", de: "Aktualisieren", tl: "I-refresh" },
    "Bibliothèque :": { en: "Library:", es: "Biblioteca:", de: "Bibliothek:", tl: "Aklatan:" },
    "Découvrir": { en: "Discover", es: "Descubrir", de: "Entdecken", tl: "Tuklasin" },
    "🎭 Ambiances & Mix ▾": { en: "🎭 Moods & Mixes ▾", es: "🎭 Ambientes y Mix ▾", de: "🎭 Stimmungen & Mixe ▾", tl: "🎭 Mga Mood at Mix ▾" },
    "Ambiances & découvertes (1 clic)": { en: "Moods & discoveries (1 click)", es: "Ambientes y descubrimientos (1 clic)", de: "Stimmungen & Entdeckungen (1 Klick)", tl: "Mga mood at tuklas (1 click)" },
    "⚙️ Filtres avancés": { en: "⚙️ Advanced filters", es: "⚙️ Filtros avanzados", de: "⚙️ Erweiterte Filter", tl: "⚙️ Mga advanced na filter" },
    "Plus d'actions, égaliseur & options audio": { en: "More actions, equalizer & audio options", es: "Más acciones, ecualizador y opciones de audio", de: "Weitere Aktionen, Equalizer & Audiooptionen", tl: "Iba pang aksyon, equalizer at audio options" },
    "Actions sur le titre": { en: "Track actions", es: "Acciones de la pista", de: "Titelaktionen", tl: "Mga aksyon sa kanta" },
    "+PL Playlist": { en: "+PL Playlist", es: "+PL Playlist", de: "+PL Playlist", tl: "+PL Playlist" },
    "↓ Télécharger": { en: "↓ Download", es: "↓ Descargar", de: "↓ Herunterladen", tl: "↓ I-download" },
    "🔗 Partager": { en: "🔗 Share", es: "🔗 Compartir", de: "🔗 Teilen", tl: "🔗 Ibahagi" },
    "🎛️ Égaliseur": { en: "🎛️ Equalizer", es: "🎛️ Ecualizador", de: "🎛️ Equalizer", tl: "🎛️ Equalizer" },
    "∞ Similaires": { en: "∞ Similar", es: "∞ Similares", de: "∞ Ähnliche", tl: "∞ Katulad" },
    "⋯ Actions ▾": { en: "⋯ Actions ▾", es: "⋯ Acciones ▾", de: "⋯ Aktionen ▾", tl: "⋯ Mga Aksyon ▾" },
    "⋯ Plus ▾": { en: "⋯ More ▾", es: "⋯ Más ▾", de: "⋯ Mehr ▾", tl: "⋯ Higit pa ▾" },
  };

  // Pattern rules for dynamic / interpolated strings
  const RULES = [
    // Queue & badges
    [/^File \((\d+)\)$/, { en: 'Queue ($1)', es: 'Cola ($1)', de: 'Warteschlange ($1)', tl: 'Pila ($1)' }],
    [/^🎶 File \((\d+)\)$/, { en: '🎶 Queue ($1)', es: '🎶 Cola ($1)', de: '🎶 Warteschlange ($1)', tl: '🎶 Pila ($1)' }],
    [/^File de lecture \((\d+) titres — ([^—]+) — ([^)]+)\)$/, {
      en: 'Playback queue ($1 tracks — $2 — $3)',
      es: 'Cola de reproducción ($1 pistas — $2 — $3)',
      de: 'Warteschlange ($1 Titel — $2 — $3)',
      tl: 'Pila ng tugtog ($1 kanta — $2 — $3)',
    }],
    [/^Aperçu \((\d+) titres — ([^—]+) — ([^)]+)\)$/, {
      en: 'Preview ($1 tracks — $2 — $3)',
      es: 'Vista previa ($1 pistas — $2 — $3)',
      de: 'Vorschau ($1 Titel — $2 — $3)',
      tl: 'Preview ($1 kanta — $2 — $3)',
    }],
    [/^Moyenne : ([\d.]+) BPM • Énergie ([\d.]+)$/, {
      en: 'Average: $1 BPM • Energy $2',
      es: 'Media: $1 BPM • Energía $2',
      de: 'Ø $1 BPM • Energie $2',
      tl: 'Karaniwan: $1 BPM • Enerhiya $2',
    }],
    [/^il y a (\d+) min$/, { en: '$1 min ago', es: 'hace $1 min', de: 'vor $1 Min.', tl: '$1 min ang nakalipas' }],
    [/^Page (\d+) \/ (\d+)$/, { en: 'Page $1 / $2', es: 'Página $1 / $2', de: 'Seite $1 / $2', tl: 'Pahina $1 / $2' }],
    [/^([\d\s.,]+) titre\(s\) trouvé\(s\)$/, { en: '$1 track(s) found', es: '$1 pista(s) encontrada(s)', de: '$1 Titel gefunden', tl: '$1 kantang nahanap' }],
    [/^([\d\s.,]+) albums — page (\d+)\/(\d+)$/, { en: '$1 albums — page $2/$3', es: '$1 álbumes — página $2/$3', de: '$1 Alben — Seite $2/$3', tl: '$1 album — pahina $2/$3' }],
    [/^([\d\s.,]+) artistes — page (\d+)\/(\d+)$/, { en: '$1 artists — page $2/$3', es: '$1 artistas — página $2/$3', de: '$1 Künstler — Seite $2/$3', tl: '$1 artista — pahina $2/$3' }],
    [/^([\d\s.,]+) \/ ([\d\s.,]+) analysés \(([\d.]+)%\)$/, { en: '$1 / $2 analyzed ($3%)', es: '$1 / $2 analizados ($3%)', de: '$1 / $2 analysiert ($3%)', tl: '$1 / $2 nasuri ($3%)' }],
    [/^([\d\s.,]+) points affichés \(sur ([\d\s.,]+) titres analysés\)\. Survolez pour inspecter, cliquez pour trouver les similaires\.$/, {
      en: '$1 points shown (out of $2 analyzed tracks). Hover to inspect, click to find similar tracks.',
      es: '$1 puntos mostrados (de $2 pistas analizadas). Pasa el cursor para inspeccionar, haz clic para ver similares.',
      de: '$1 Punkte angezeigt (von $2 analysierten Titeln). Überfahren zum Prüfen, klicken für ähnliche Titel.',
      tl: '$1 puntong ipinapakita (sa $2 nasuring kanta). Itapat upang suriin, i-click para sa katulad na kanta.',
    }],

    // Now playing pill
    [/^(\d+) en écoute • (\d+) salons?$/, { en: '$1 listening • $2 room(s)', es: '$1 escuchando • $2 sala(s)', de: '$1 hören zu • $2 Raum/Räume', tl: '$1 nakikinig • $2 silid' }],
    [/^(\d+) en écoute$/, { en: '$1 listening', es: '$1 escuchando', de: '$1 hören zu', tl: '$1 nakikinig' }],
    [/^(\d+) salons?$/, { en: '$1 room(s)', es: '$1 sala(s)', de: '$1 Raum/Räume', tl: '$1 silid' }],
    [/^Écoute de (.+)$/, { en: '$1\'s stream', es: 'Escucha de $1', de: '$1s Stream', tl: 'Stream ni $1' }],

    // Headings with counters
    [/^Gestion des utilisateurs \((\d+)\)$/, { en: 'User management ($1)', es: 'Gestión de usuarios ($1)', de: 'Benutzerverwaltung ($1)', tl: 'Pamamahala ng mga user ($1)' }],
    [/^Journal des écoutes \(([\d\s.,]+)\)$/, { en: 'Play history ($1)', es: 'Historial de reproducción ($1)', de: 'Wiedergabeprotokoll ($1)', tl: 'Kasaysayan ng pakikinig ($1)' }],
    [/^Qui a écouté quoi \(([\d\s.,]+)\)$/, { en: 'Who listened to what ($1)', es: 'Quién escuchó qué ($1)', de: 'Wer hat was gehört ($1)', tl: 'Sino ang nakinig sa ano ($1)' }],
    [/^([\d\s.,]+) artistes distincts$/, { en: '$1 distinct artists', es: '$1 artistas distintos', de: '$1 verschiedene Künstler', tl: '$1 iba\'t ibang artista' }],
    [/^il y a (\d+) h$/, { en: '$1 h ago', es: 'hace $1 h', de: 'vor $1 Std.', tl: '$1 oras ang nakalipas' }],
    [/^Filtrer le journal sur (.+)$/, { en: 'Filter log by $1', es: 'Filtrar historial por $1', de: 'Protokoll nach $1 filtern', tl: 'I-filter ang talaan kay $1' }],
    [/^Albums favoris \((\d+)\)$/, { en: 'Favorite albums ($1)', es: 'Álbumes favoritos ($1)', de: 'Lieblingsalben ($1)', tl: 'Mga paboritong album ($1)' }],
    [/^Titres favoris \((\d+)\)$/, { en: 'Favorite tracks ($1)', es: 'Pistas favoritas ($1)', de: 'Lieblingstitel ($1)', tl: 'Mga paboritong kanta ($1)' }],
    [/^Écoutés récemment \((\d+)\)$/, { en: 'Recently played ($1)', es: 'Escuchados recientemente ($1)', de: 'Zuletzt gehört ($1)', tl: 'Kamakailang pinakinggan ($1)' }],
    [/^🩺 Audit de la bibliothèque \(([\d\s.,]+) titres • ([\d\s.,]+) albums\)$/, {
      en: '🩺 Library audit ($1 tracks • $2 albums)',
      es: '🩺 Auditoría de biblioteca ($1 pistas • $2 álbumes)',
      de: '🩺 Bibliotheksprüfung ($1 Titel • $2 Alben)',
      tl: '🩺 Pagsusuri ng aklatan ($1 kanta • $2 album)',
    }],
    [/^Doublons \((\d+)\)$/, { en: 'Duplicates ($1)', es: 'Duplicados ($1)', de: 'Duplikate ($1)', tl: 'Mga doble ($1)' }],
    [/^Pistes manquantes \((\d+)\)$/, { en: 'Missing tracks ($1)', es: 'Pistas faltantes ($1)', de: 'Fehlende Titel ($1)', tl: 'Kulang na kanta ($1)' }],
    [/^Sans pochette \((\d+)\)$/, { en: 'Missing cover ($1)', es: 'Sin portada ($1)', de: 'Ohne Cover ($1)', tl: 'Walang pabalat ($1)' }],
    [/^Albums de (\d+) \((\d+)\)$/, { en: 'Albums from $1 ($2)', es: 'Álbumes de $1 ($2)', de: 'Alben aus $1 ($2)', tl: 'Mga album noong $1 ($2)' }],
    [/^Artistes en commun \((\d+)\)$/, { en: 'Shared artists ($1)', es: 'Artistas en común ($1)', de: 'Gemeinsame Künstler ($1)', tl: 'Magkaparehong artista ($1)' }],
    [/^À découvrir chez (.+)$/, { en: 'To discover from $1', es: 'Por descubrir en $1', de: 'Zu entdecken bei $1', tl: 'Tuklasin mula kay $1' }],
    [/^Mix Duo \((\d+) titres enchaînés\)$/, { en: 'Duo Mix ($1 blended tracks)', es: 'Mix Dúo ($1 pistas enlazadas)', de: 'Duo-Mix ($1 gemischte Titel)', tl: 'Mix Duo ($1 pinagsamang kanta)' }],
    [/^Match musical : (.+) × (.+)$/, { en: 'Musical match: $1 × $2', es: 'Afinidad musical: $1 × $2', de: 'Musik-Match: $1 × $2', tl: 'Tugmang musika: $1 × $2' }],
    [/^(\d+)% compatible$/, { en: '$1% match', es: '$1% compatible', de: '$1% kompatibel', tl: '$1% tugma' }],
    [/^(\d+) artiste\(s\) en commun$/, { en: '$1 shared artist(s)', es: '$1 artista(s) en común', de: '$1 gemeinsame(r) Künstler', tl: '$1 magkaparehong artista' }],
    [/^🔗 Liens de partage invités \((\d+)\)$/, { en: '🔗 Guest share links ($1)', es: '🔗 Enlaces de invitado ($1)', de: '🔗 Gast-Freigabelinks ($1)', tl: '🔗 Mga link ng bisita ($1)' }],
    [/^🎯 Blind Test — Manche (\d+) \/ (\d+)$/, { en: '🎯 Blind Test — Round $1 / $2', es: '🎯 Blind Test — Ronda $1 / $2', de: '🎯 Blindtest — Runde $1 / $2', tl: '🎯 Blind Test — Round $1 / $2' }],
    [/^🎯 Blind Test musical \(Multijoueur salon\)$/, { en: '🎯 Music Blind Test (Room Multiplayer)', es: '🎯 Blind Test musical (Multijugador)', de: '🎯 Musik-Blindtest (Raum-Mehrspieler)', tl: '🎯 Blind Test ng Musika (Multiplayer)' }],
    [/^Auditeurs connectés \((\d+)\)$/, { en: 'Connected listeners ($1)', es: 'Oyentes conectados ($1)', de: 'Verbundene Zuhörer ($1)', tl: 'Mga nakakonektang tagapakinig ($1)' }],
    [/^Hôte : (.+) • (.+)$/, (m, lang) => {
      const mode = translateText(m[2], lang);
      return ({ en: `Host: ${m[1]} • ${mode}`, es: `Anfitrión: ${m[1]} • ${mode}`, de: `Host: ${m[1]} • ${mode}`, tl: `Host: ${m[1]} • ${mode}` })[lang];
    }],
    [/^Rétrospective de (.+)$/, { en: '$1\'s retrospective', es: 'Retrospectiva de $1', de: 'Rückblick von $1', tl: 'Buod ni $1' }],
    [/^Titres similaires à « (.+) »$/, { en: 'Tracks similar to “$1”', es: 'Pistas similares a « $1 »', de: 'Ähnliche Titel zu „$1“', tl: 'Mga kantang katulad ng “$1”' }],
    [/^(\d+) albums? • (\d+) titres?$/, { en: '$1 album(s) • $2 track(s)', es: '$1 álbum(es) • $2 pista(s)', de: '$1 Album/Alben • $2 Titel', tl: '$1 album • $2 kanta' }],
    [/^(\d+) titres?$/, { en: '$1 track(s)', es: '$1 pista(s)', de: '$1 Titel', tl: '$1 kanta' }],
    [/^(\d+) titres? • ([^•]+) • ([^•]+)$/, { en: '$1 track(s) • $2 • $3', es: '$1 pista(s) • $2 • $3', de: '$1 Titel • $2 • $3', tl: '$1 kanta • $2 • $3' }],

    // Tooltips with dynamic names
    [/^Voir la fiche de (.+)$/, { en: 'View artist $1', es: 'Ver ficha de $1', de: 'Künstler $1 öffnen', tl: 'Tingnan ang artistang $1' }],
    [/^Ouvrir l'album (.+)$/, { en: 'Open album $1', es: 'Abrir álbum $1', de: 'Album $1 öffnen', tl: 'Buksan ang album na $1' }],
    [/^Dans : (.+)$/, { en: 'In: $1', es: 'En: $1', de: 'In: $1', tl: 'Nasa: $1' }],
    [/^Déjà dans : (.+)$/, { en: 'Already in: $1', es: 'Ya en: $1', de: 'Bereits in: $1', tl: 'Nasa loob na ng: $1' }],
    [/^▶ Lancer sur (.+)$/, { en: '▶ Play on $1', es: '▶ Reproducir en $1', de: '▶ Auf $1 starten', tl: '▶ Patugtugin sa $1' }],
    [/^Charge la file et déclenche le webhook de (.+)$/, {
      en: 'Stages the queue and triggers $1\'s webhook',
      es: 'Carga la cola y activa el webhook de $1',
      de: 'Lädt die Warteschlange und löst den Webhook von $1 aus',
      tl: 'Inihahanda ang pila at pinapagana ang webhook ng $1',
    }],
    [/^Extinction douce dans (.+)\.$/, { en: 'Soft fade-out in $1.', es: 'Apagado suave en $1.', de: 'Sanftes Ausblenden in $1.', tl: 'Banayad na hihinto sa loob ng $1.' }],
    [/^Envoyer (.+)$/, { en: 'Send $1', es: 'Enviar $1', de: '$1 senden', tl: 'Ipadala ang $1' }],

    // Toasts, prompts, confirms
    [/^📻 Ajouté au salon : (.+)$/, { en: '📻 Added to room: $1', es: '📻 Añadido a la sala: $1', de: '📻 Zum Raum hinzugefügt: $1', tl: '📻 Idinagdag sa silid: $1' }],
    [/^Lecture démarrée : (.+)$/, { en: 'Now playing: $1', es: 'Reproduciendo: $1', de: 'Wiedergabe gestartet: $1', tl: 'Tumutugtog ngayon: $1' }],
    [/^Ajouté à la file \(#(\d+)\) : (.+)$/, { en: 'Added to queue (#$1): $2', es: 'Añadido a la cola (#$1): $2', de: 'Zur Warteschlange (#$1) hinzugefügt: $2', tl: 'Idinagdag sa pila (#$1): $2' }],
    [/^📻 Lire ensuite dans le salon : (.+)$/, { en: '📻 Playing next in room: $1', es: '📻 Siguiente en la sala: $1', de: '📻 Als Nächstes im Raum: $1', tl: '📻 Susunod sa silid: $1' }],
    [/^Lire ensuite : (.+)$/, { en: 'Playing next: $1', es: 'Siguiente: $1', de: 'Als Nächstes: $1', tl: 'Susunod na tutugtog: $1' }],
    [/^📻 (\d+) titre\(s\) ajouté\(s\) au salon(.*)\.$/, { en: '📻 $1 track(s) added to room$2.', es: '📻 $1 pista(s) añadida(s) a la sala$2.', de: '📻 $1 Titel zum Raum hinzugefügt$2.', tl: '📻 $1 kanta ang idinagdag sa silid$2.' }],
    [/^(\d+) titre\(s\) ajouté\(s\) juste après le morceau en cours(.*)\.$/, {
      en: '$1 track(s) queued right after current track$2.',
      es: '$1 pista(s) añadida(s) justo después de la pista actual$2.',
      de: '$1 Titel direkt nach dem aktuellen Titel eingereiht$2.',
      tl: '$1 kanta ang isiningit kasunod ng kasalukuyang kanta$2.',
    }],
    [/^File enregistrée en playlist « (.+) » \((\d+) titres\) !$/, {
      en: 'Queue saved as playlist “$1” ($2 tracks)!',
      es: '¡Cola guardada como playlist « $1 » ($2 pistas)!',
      de: 'Warteschlange als Playlist „$1“ ($2 Titel) gespeichert!',
      tl: 'Nai-save ang pila bilang playlist “$1” ($2 kanta)!',
    }],
    [/^∞ Radio infinie lancée autour de (.+)$/, { en: '∞ Infinite Radio started around $1', es: '∞ Radio infinita iniciada con $1', de: '∞ Endlos-Radio gestartet mit $1', tl: '∞ Sinimulan ang Walang hanggang Radyo gamit ang $1' }],
    [/^Impossible de lire « (.+) » \(fichier vide ou illisible\)\.$/, {
      en: 'Unable to play “$1” (empty or unreadable file).',
      es: 'No se puede reproducir « $1 » (archivo vacío o ilegible).',
      de: '„$1“ kann nicht abgespielt werden (leere oder unlesbare Datei).',
      tl: 'Hindi mapatugtog ang “$1” (walang laman o hindi mabasa ang file).',
    }],
    [/^🌙 Minuterie réglée sur (\d+) minutes\.$/, { en: '🌙 Sleep timer set to $1 minutes.', es: '🌙 Temporizador ajustado a $1 minutos.', de: '🌙 Sleep-Timer auf $1 Minuten gestellt.', tl: '🌙 Naka-set ang sleep timer sa $1 minuto.' }],
    [/^Fondu enchaîné : (\d+) s\.$/, { en: 'Crossfade: $1 s.', es: 'Fundido encadenado: $1 s.', de: 'Überblendung: $1 s.', tl: 'Crossfade: $1 s.' }],
    [/^Playlist renommée en « (.+) »\.$/, { en: 'Playlist renamed to “$1”.', es: 'Playlist renombrada a « $1 ».', de: 'Playlist umbenannt in „$1“.', tl: 'Pinalitan ang pangalan ng playlist sa “$1”.' }],
    [/^Playlist « (.+) » passée en (publique|privée)\.$/, (m, lang) => {
      const pub = m[2] === 'publique';
      return ({
        en: `Playlist “${m[1]}” is now ${pub ? 'public' : 'private'}.`,
        es: `Playlist « ${m[1]} » ahora es ${pub ? 'pública' : 'privada'}.`,
        de: `Playlist „${m[1]}“ ist jetzt ${pub ? 'öffentlich' : 'privat'}.`,
        tl: `Ang playlist na “${m[1]}” ay ${pub ? 'publiko' : 'pribado'} na.`,
      })[lang];
    }],
    [/^Supprimer « (.+) » de la base SQLite \? \(Les fichiers MP3 ne sont pas touchés\.\)$/, {
      en: 'Delete “$1” from the database? (MP3 files are not touched.)',
      es: '¿Eliminar « $1 » de la base de datos? (Los archivos MP3 no se tocan.)',
      de: '„$1“ aus der Datenbank löschen? (MP3-Dateien bleiben unberührt.)',
      tl: 'Tanggalin ang “$1” sa database? (Hindi gagalawin ang mga MP3 file.)',
    }],
    [/^Playlist « (.+) » supprimée\.$/, { en: 'Playlist “$1” deleted.', es: 'Playlist « $1 » eliminada.', de: 'Playlist „$1“ gelöscht.', tl: 'Tinanggal ang playlist “$1”.' }],
    [/^Playlist « (.+) » enregistrée \((\d+) titres\) !$/, {
      en: 'Playlist “$1” saved ($2 tracks)!',
      es: '¡Playlist « $1 » guardada ($2 pistas)!',
      de: 'Playlist „$1“ gespeichert ($2 Titel)!',
      tl: 'Nai-save ang playlist “$1” ($2 kanta)!',
    }],
    [/^Playlist « (.+) » enregistrée !$/, { en: 'Playlist “$1” saved!', es: '¡Playlist « $1 » guardada!', de: 'Playlist „$1“ gespeichert!', tl: 'Nai-save ang playlist “$1”!' }],
    [/^Playlist « (.+) » créée \((\d+) titre\(s\)\)\.$/, {
      en: 'Playlist “$1” created ($2 track(s)).',
      es: 'Playlist « $1 » creada ($2 pista(s)).',
      de: 'Playlist „$1“ erstellt ($2 Titel).',
      tl: 'Nagawa ang playlist “$1” ($2 kanta).',
    }],
    [/^Playlist dynamique « (.+) » enregistrée \((\d+) titres\) !$/, {
      en: 'Smart playlist “$1” saved ($2 tracks)!',
      es: '¡Playlist dinámica « $1 » guardada ($2 pistas)!',
      de: 'Dynamische Playlist „$1“ gespeichert ($2 Titel)!',
      tl: 'Nai-save ang smart playlist “$1” ($2 kanta)!',
    }],
    [/^\+(\d+) titre\(s\) ajouté\(s\) à « (.+) » \((\d+) au total\)\.$/, {
      en: '+$1 track(s) added to “$2” ($3 total).',
      es: '+$1 pista(s) añadida(s) a « $2 » ($3 en total).',
      de: '+$1 Titel zu „$2“ hinzugefügt ($3 gesamt).',
      tl: '+$1 kanta ang idinagdag sa “$2” ($3 kabuuan).',
    }],
    [/^Nouveau mot de passe pour (.+) \(min\. 4 caractères\) :$/, {
      en: 'New password for $1 (min. 4 characters):',
      es: 'Nueva contraseña para $1 (mín. 4 caracteres):',
      de: 'Neues Passwort für $1 (min. 4 Zeichen):',
      tl: 'Bagong password para kay $1 (min. 4 karakter):',
    }],
    [/^Mot de passe de (.+) mis à jour\.$/, { en: 'Password updated for $1.', es: 'Contraseña de $1 actualizada.', de: 'Passwort für $1 aktualisiert.', tl: 'Na-update ang password para kay $1.' }],
    [/^Rôle mis à jour \((.+)\)\.$/, { en: 'Role updated ($1).', es: 'Rol actualizado ($1).', de: 'Rolle aktualisiert ($1).', tl: 'Na-update ang tungkulin ($1).' }],
    [/^Supprimer l'utilisateur « (.+) » ainsi que ses favoris et son historique \?$/, {
      en: 'Delete user “$1” along with their favorites and play history?',
      es: '¿Eliminar al usuario « $1 » junto con sus favoritos e historial?',
      de: 'Benutzer „$1“ samt Favoriten und Hörverlauf löschen?',
      tl: 'Tanggalin ang user na “$1” kasama ang kanyang mga paborito at kasaysayan?',
    }],
    [/^Utilisateur « (.+) » supprimé\.$/, { en: 'User “$1” deleted.', es: 'Usuario « $1 » eliminado.', de: 'Benutzer „$1“ gelöscht.', tl: 'Tinanggal ang user na “$1”.' }],
    [/^Scan terminé : \+(\d+) maj, -(\d+) supprimé\(s\)\.$/, {
      en: 'Scan finished: +$1 updated, -$2 removed.',
      es: 'Escaneo terminado: +$1 act., -$2 eliminados.',
      de: 'Scan abgeschlossen: +$1 aktualisiert, -$2 entfernt.',
      tl: 'Tapos na ang scan: +$1 na-update, -$2 tinanggal.',
    }],
    [/^Lecture : (.+)$/, { en: 'Playing: $1', es: 'Reproduciendo: $1', de: 'Wiedergabe: $1', tl: 'Pinapatugtog: $1' }],
    [/^🔀 Lecture aléatoire \((\d+) titres?\)$/, { en: '🔀 Shuffle play ($1 tracks)', es: '🔀 Reproducción aleatoria ($1 pistas)', de: '🔀 Zufallswiedergabe ($1 Titel)', tl: '🔀 Random na tugtog ($1 kanta)' }],
    [/^Aucun titre disponible pour « (.+) »\.$/, { en: 'No tracks available for “$1”.', es: 'No hay pistas disponibles para « $1 ».', de: 'Keine Titel verfügbar für „$1“.', tl: 'Walang magagamit na kanta para sa “$1”.' }],
    [/^🎧 À l'écoute avec (.+) : (.+)$/, { en: '🎧 Listening along with $1: $2', es: '🎧 Escuchando con $1: $2', de: '🎧 Hört mit $1: $2', tl: '🎧 Nakikinig kasabay ni $1: $2' }],
    [/^🔗 Lien copié \((.+)\) !$/, { en: '🔗 Link copied ($1)!', es: '¡🔗 Enlace copiado ($1)!', de: '🔗 Link kopiert ($1)!', tl: '🔗 Nakopya ang link ($1)!' }],
    [/^🔗 Lien copié !$/, { en: '🔗 Link copied!', es: '¡🔗 Enlace copiado!', de: '🔗 Link kopiert!', tl: '🔗 Nakopya ang link!' }],
    [/^📻 Salon « (.+) » créé !$/, { en: '📻 Room “$1” created!', es: '¡📻 Sala « $1 » creada!', de: '📻 Raum „$1“ erstellt!', tl: '📻 Nagawa na ang silid “$1”!' }],
    [/^📻 Connecté au salon « (.+) »$/, { en: '📻 Connected to room “$1”', es: '📻 Conectado a la sala « $1 »', de: '📻 Mit Raum „$1“ verbunden', tl: '📻 Nakakonekta sa silid “$1”' }],
    [/^Préréglage EQ : (.+)$/, (m, lang) => {
      const lbl = translateText(m[1], lang);
      return ({ en: `EQ preset: ${lbl}`, es: `Preajuste EQ: ${lbl}`, de: `EQ-Preset: ${lbl}`, tl: `EQ preset: ${lbl}` })[lang];
    }],
    [/^Créer un lien de partage invité pour « (.+) »\.\nDurée de validité en jours \(0 = illimité\) :$/, {
      en: 'Create a guest share link for “$1”.\nValidity in days (0 = unlimited):',
      es: 'Crear un enlace de invitado para « $1 ».\nValidez en días (0 = ilimitado):',
      de: 'Gast-Freigabelink für „$1“ erstellen.\nGültigkeit in Tagen (0 = unbegrenzt):',
      tl: 'Gumawa ng link ng bisita para sa “$1”.\nTagal sa mga araw (0 = walang limitasyon):',
    }],
    [/^Retiré du cache hors-ligne : (.+)$/, { en: 'Removed from offline cache: $1', es: 'Quitado de caché sin conexión: $1', de: 'Aus Offline-Cache entfernt: $1', tl: 'Inalis sa offline cache: $1' }],
    [/^✈️ « (.+) » sauvegardé hors-ligne \((\d+)\/(\d+) titres\) !$/, {
      en: '✈️ “$1” saved offline ($2/$3 tracks)!',
      es: '¡✈️ « $1 » guardado sin conexión ($2/$3 pistas)!',
      de: '✈️ „$1“ offline gespeichert ($2/$3 Titel)!',
      tl: '✈️ Nai-save nang offline ang “$1” ($2/$3 kanta)!',
    }],
    [/^🎉 Bravo ! (.+) trouvé \(\+(\d+) pts\) !$/, {
      en: '🎉 Nice! $1 found (+$2 pts)!',
      es: '¡🎉 Bien! $1 acertado (+$2 pts)!',
      de: '🎉 Stark! $1 erraten (+$2 Pkt.)!',
      tl: '🎉 Galing! Nahulaan ang $1 (+$2 pts)!',
    }],
    [/^Lancé sur (.+) !$/, { en: 'Started on $1!', es: '¡Iniciado en $1!', de: 'Auf $1 gestartet!', tl: 'Pinatugtog sa $1!' }],
    [/^Webhook (.+) OK \((.+)\)$/, { en: 'Webhook $1 OK ($2)', es: 'Webhook $1 OK ($2)', de: 'Webhook $1 OK ($2)', tl: 'Webhook $1 OK ($2)' }],
    [/^([\d\s.,]+) artistes • ([\d\s.,]+) albums$/, { en: '$1 artists • $2 albums', es: '$1 artistas • $2 álbumes', de: '$1 Künstler • $2 Alben', tl: '$1 artista • $2 album' }],
    [/^v2 enrichi : ([\d\s.,]+) \(([\d.]+)%\)$/, { en: 'v2 enriched: $1 ($2%)', es: 'v2 enriquecido: $1 ($2%)', de: 'v2 erweitert: $1 ($2%)', tl: 'Pinagyamang v2: $1 ($2%)' }],
    [/^Parcours du dossier musical : ([\d\s.,]+) MP3 détectés…(.*)$/, { en: 'Scanning music folder: $1 MP3s found…$2', es: 'Escaneando carpeta musical: $1 MP3 detectados…$2', de: 'Durchsuche Musikordner: $1 MP3s erkannt…$2', tl: 'Sinusuri ang folder ng musika: $1 MP3 nahanap…$2' }],
    [/^Lecture des tags ID3 : ([\d\s.,]+) \/ ([\d\s.,]+) \((\d+)%\)…(.*)$/, { en: 'Reading ID3 tags: $1 / $2 ($3%)…$4', es: 'Leyendo etiquetas ID3: $1 / $2 ($3%)…$4', de: 'Lese ID3-Tags: $1 / $2 ($3%)…$4', tl: 'Binabasa ang mga ID3 tag: $1 / $2 ($3%)…$4' }],
    [/^Analyse audio : ([\d\s.,]+) \/ ([\d\s.,]+) \((\d+)%\)…(.*)$/, { en: 'Audio analysis: $1 / $2 ($3%)…$4', es: 'Análisis de audio: $1 / $2 ($3%)…$4', de: 'Audioanalyse: $1 / $2 ($3%)…$4', tl: 'Pagsusuri ng audio: $1 / $2 ($3%)…$4' }],
    [/^Terminé le (.+)$/, { en: 'Finished on $1', es: 'Terminado el $1', de: 'Abgeschlossen am $1', tl: 'Natapos noong $1' }],
    [/^sur (\d+) jour\(s\) actif\(s\)$/, { en: 'across $1 active day(s)', es: 'en $1 día(s) activo(s)', de: 'an $1 aktiven Tag(en)', tl: 'sa $1 aktibong araw' }],
    [/^([\d\s.,]+) minutes cumulées$/, { en: '$1 total minutes', es: '$1 minutos acumulados', de: '$1 Minuten gesamt', tl: '$1 kabuuang minuto' }],
    [/^(\d+) titre\(s\) • Sauvegardé le (.+)$/, { en: '$1 track(s) • Saved on $2', es: '$1 pista(s) • Guardado el $2', de: '$1 Titel • Gespeichert am $2', tl: '$1 kanta • Nai-save noong $2' }],
    [/^Mise à jour automatique • (.+)$/, { en: 'Auto-updated • $1', es: 'Actualización automática • $1', de: 'Automatisch aktualisiert • $1', tl: 'Awtomatikong ina-update • $1' }],
    [/^(\d+) titres • ([^•]+) • ([^•]+) • (\d+) BPM • énerg ([\d.]+)(.*)$/, {
      en: '$1 tracks • $2 • $3 • $4 BPM • energy $5$6',
      es: '$1 pistas • $2 • $3 • $4 BPM • energ. $5$6',
      de: '$1 Titel • $2 • $3 • $4 BPM • Energ. $5$6',
      tl: '$1 kanta • $2 • $3 • $4 BPM • enerhiya $5$6',
    }],
  ];

  function normalizeLangCode(raw) {
    const low = String(raw || '').toLowerCase().trim();
    if (!low) return '';
    const base = low.split(/[-_]/)[0];
    if (base === 'fil' || base === 'tl') return 'tl';
    return LANGS[base] ? base : '';
  }

  function detectLang() {
    try {
      const qp = normalizeLangCode(new URLSearchParams(window.location.search).get('lang'));
      if (qp) return qp;
    } catch {}
    try {
      const saved = normalizeLangCode(localStorage.getItem(STORAGE_KEY));
      if (saved) return saved;
    } catch {}
    const navs = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || 'fr'];
    for (const l of navs) {
      const code = normalizeLangCode(l);
      if (code) return code;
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
    const c = normalizeLangCode(code);
    if (!c || !LANGS[c]) return;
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
