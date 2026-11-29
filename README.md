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
- **Base SQLite locale** (`~/.cache/smart-playlist/library.db`) :
  - Indexation incrémentale de `/stock/mp3` (ne ré-analyse jamais les fichiers inchangés, interruptible proprement avec `Ctrl+C`),
  - **Stockage des playlists en base** (avec leurs critères de génération pour pouvoir les consulter, renommer, ré-exporter ou rafraîchir après l'ajout de nouveaux CDs),
  - **Import de playlists existantes (`.m3u` / `.m3u8`)** — fichier seul ou dossier entier, avec résolution tolérante des chemins (relatifs, absolus, Windows `\`, `file://`, UTF-8/Latin-1, point de montage différent).
- **Assistant interactif dans le terminal** :
  - **7 ambiances prédéfinies** : Calme/Détente, Énergique/Sport, Focus/Travail, Soirée/Groovy, Nocturne/Mélancolique, Réveil progressif, Acoustique/Organique,
  - **Mode Radio (similarité acoustique)** à partir d'un titre, d'un artiste **ou d'une playlist enregistrée/importée**,
  - **Mode sur-mesure** (BPM, énergie, timbre, genre, décennie),
  - **Mixage intelligent** : limite max par artiste, anti-doublons consécutifs, enchaînement fluide (transitions douces BPM/énergie) ou montée/descente progressive.
- **Export `.m3u8` (UTF-8)** avec chemins absolus ou relatifs (VLC, Navidrome, MPD, Jellyfin, autoradio…).

## Utilisation

```bash
# Lancer l'assistant interactif
smartpl

# Indexer / mettre à jour la bibliothèque NAS (ou limiter à 50 titres pour tester)
smartpl index --workers 10
smartpl index --limit 50
# Mettre à niveau d'anciens titres analysés en v1 vers l'analyse enrichie v2
smartpl index --upgrade --workers 10

# Importer une playlist existante ou tout un dossier de playlists .m3u/.m3u8
smartpl import /stock/mp3/playlists
smartpl import ma_playlist.m3u --name "Mes classiques"

# Lister et exporter les playlists enregistrées en base
smartpl playlists
smartpl export "Mes classiques" -o /stock/mp3/playlists/classiques.m3u8 --relative

# Générer directement en ligne de commande (avec sauvegarde en base et/ou export M3U8)
smartpl mood calme --save "Détente" -o calme.m3u8 --minutes 45 --relative
smartpl similar "The Durutti Column" --save "Radio Durutti" -o radio.m3u8 --count 20
smartpl similar "Mes classiques" --from-playlist --save "Dans l'esprit classiques" -o esprit.m3u8
```
