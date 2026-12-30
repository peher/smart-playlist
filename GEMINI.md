# Règles du projet smart-playlist (zikPR)

- Toujours répondre à l'utilisateur en français.
- À chaque mise à jour de `/home/pat/dev/smart-playlist` :
  1. Exécuter `python3 tests/test_smartpl.py` et vérifier que `ALL_SMARTPL_TESTS_PASSED` s'affiche.
  2. Exécuter séparément `git add`, `git commit` et `git push origin main`.
  3. Tirer les modifications sur le serveur (`ssh -x -o BatchMode=yes peher "git -C /home/Pat/smart-playlist pull --ff-only origin main"`). Si des fichiers Python backend ont changé, rappeler à l'utilisateur de lancer `sudo systemctl restart smartpl` sur `peher`.
- Si des modifications concernent aussi l'application Android (`/home/pat/dev/zikpr-android`), la tester, incrémenter sa version, compiler l'APK *release*, commiter, pousser vers `origin/main` et déployer l'APK dans `peher:/home/Pat/.local/share/smart-playlist/android_app/`.
- Format des commandes : pour préserver l'auto-approbation par préfixe (*Always allow*), exécuter chaque commande `git`, `scp` et `ssh` séparément et sous forme simple (sans `&&`, `;`, `|`, `$(...)` ni variables d'environnement inline inutiles).
