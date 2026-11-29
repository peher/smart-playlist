# smart-playlist (`smartpl`)

Générateur de playlists musicales intelligentes **100 % local** (sans aucune dépendance externe à installer : `python3` + `ffmpeg` + `mutagen` + `sqlite3`).

## Fonctionnalités

- **Analyse audio locale rapide** (une seule passe `ffmpeg` par fichier, parallélisée sur plusieurs cœurs) :
  - Tempo estimé (**BPM**) et régularité rythmique (*beat clarity*),
  - Loudness perçue (**LUFS**) et dynamique (**LRA**),
  - Timbre et brillance (*centroid*, *rolloff*, *flatness*, *flux*),
  - Équilibre spectral **basses / médiums / aigus**,
  - Indices synthétiques : **énergie**, **brillance**, **groove**.
- **Base SQLite locale** (`~/.cache/smart-playlist/library.db`) :
  - Indexation incrémentale de `/stock/mp3` (ne ré-analyse jamais les fichiers inchangés, interruptible proprement avec `Ctrl+C`),
  - **Stockage des playlists en base** (avec leurs critères de génération pour pouvoir les consulter, renommer, ré-exporter ou rafraîchir après l'ajout de nouveaux CDs),
  - **Import de playlists existantes (`.m3u` / `.m3u8`)** — fichier seul ou dossier entier, avec résolution tolérante des chemins (relatifs, absolus, Windows `\`, `file://`, UTF-8/Latin-1, point de montage différent).
- **Assistant interactif dans le terminal** :
  - **6 ambiances prédéfinies** : Calme/Détente, Énergique/Sport, Focus/Travail, Soirée/Groovy, Nocturne/Mélancolique, Réveil progressif,
  - **Mode Radio (similarité acoustique)** à partir d'un titre, d'un artiste **ou d'une playlist enregistrée/importée**,
  - **Mode sur-mesure** (BPM, énergie, timbre, genre, décennie),
  - **Mixage intelligent** : limite max par artiste, anti-doublons consécutifs, enchaînement fluide (transitions douces BPM/énergie) ou montée/descente progressive.
- **Export `.m3u8` (UTF-8)** avec chemins absolus ou relatifs (VLC, Navidrome, MPD, Jellyfin, autoradio…).

## Utilisation

```bash
# Lancer l'assistant interactif
smartpl

# Indexer / mettre à jour la bibliothèque NAS (ou limiter à 50 titres pour tester)
smartpl index
smartpl index --limit 50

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
