# smart-playlist (`smartpl`)

Générateur de playlists musicales intelligentes **100 % local** (sans aucune dépendance externe à installer : `python3` + `ffmpeg` + `mutagen` + `sqlite3`).

## Fonctionnalités

- **Analyse audio locale rapide v2** (une seule passe `ffmpeg` multi-segments 3×10 s à 22 %, 48 % et 72 %, parallélisée, sans aucune dépendance externe) :
  - Tempo estimé (**BPM**), régularité rythmique (*beat clarity*) et **densité d'attaques** (*onset density*),
  - Loudness perçue (**LUFS**), dynamique (**LRA**), **facteur de crête** (*crest factor*) et **variance dynamique** multi-segments,
  - **12 MFCC** (timbre fin pour un Mode Radio ultra-précis),
  - **Tonalité, mode majeur/mineur & code Camelot** (transitions harmoniques façon DJ + affinage émotionnel),
  - **Indice Vocal / Instrumental** (bande vocale + focus stéréo Mid/Side + modulation syllabique 3–6 Hz) et **indice Acoustique**,
  - Équilibre spectral **basses / médiums / aigus**, **énergie**, **brillance**, **groove**.
- **Base SQLite locale persistante** (`~/.local/share/smart-playlist/library.db`, avec migration automatique depuis `~/.cache/smart-playlist/library.db` et commande `smartpl backup`) :
  - Indexation incrémentale de `/stock/mp3` (ne ré-analyse jamais les fichiers inchangés, interruptible proprement avec `Ctrl+C`),
  - **Stockage des playlists en base** (avec leurs critères de génération pour pouvoir les consulter, renommer, ré-exporter ou rafraîchir après l'ajout de nouveaux CDs),
  - **Import de playlists existantes (`.m3u` / `.m3u8`)** — fichier seul ou dossier entier, avec résolution tolérante des chemins (relatifs, absolus, Windows `\`, `file://`, UTF-8/Latin-1, point de montage différent).
- **Assistant interactif dans le terminal** :
  - **7 ambiances prédéfinies** : Calme/Détente, Énergique/Sport, Focus/Travail, Soirée/Groovy, Nocturne/Mélancolique, Réveil progressif, Acoustique/Organique,
  - **Mode Radio (similarité acoustique)** à partir d'un titre, d'un artiste **ou d'une playlist enregistrée/importée**,
  - **Mode sur-mesure** (BPM, énergie, timbre, genre, décennie),
  - **Mixage intelligent** : limite max par artiste, anti-doublons consécutifs, enchaînement fluide (transitions douces BPM/énergie) ou montée/descente progressive.
- **Export `.m3u8` (UTF-8)** avec chemins absolus ou relatifs (VLC, Navidrome, MPD, Jellyfin, autoradio…).
- **Interface web locale (`smartpl web`)** : tableau de bord graphique (nuage de points BPM/énergie interactif, roue de Camelot, profil radar, histogrammes), explorateur des pistes, analyse des playlists (courbes BPM/énergie), **lecteur audio intégré avec pochettes** (streaming Range/seek, file d'attente, précédent/suivant), et générateur visuel — 100 % hors-ligne sans aucune dépendance.

## Utilisation

```bash
# Lancer l'assistant interactif dans le terminal
smartpl

# Lancer l'interface web locale (http://127.0.0.1:8765)
smartpl web
smartpl web --port 8080 --no-open

# Indexer / mettre à jour la bibliothèque NAS (playlists en priorité ou uniquement)
smartpl index --playlists-first --workers 10
smartpl index --playlists-only --workers 10
smartpl index --upgrade --workers 10

# Importer une playlist existante ou tout un dossier de playlists .m3u/.m3u8
smartpl import /stock/mp3/playlists
smartpl import ma_playlist.m3u --name "Mes classiques"

# Lister et exporter les playlists enregistrées en base
smartpl playlists
smartpl export "Mes classiques" -o /stock/mp3/playlists/classiques.m3u8 --relative

# Générer directement en ligne de commande (durée, nombre de titres ou taille en Mo, sans doublons)
smartpl mood calme --save "Détente" -o calme.m3u8 --minutes 45 --exclude-used --relative
smartpl similar --from-all-playlists --exclude-used --mb 700 --save "Patrick36" -o Patrick36.m3u8

# Sauvegarder la base SQLite à chaud (ex. vers le NAS)
smartpl backup /stock/backups/
```
