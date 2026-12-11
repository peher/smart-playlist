# Configuration de la Skill Alexa **zikPR** (`ma platine`)

La skill fonctionne **gratuitement** et sans publication publique en la laissant en mode **Développement / Test** sur le même compte Amazon que vos enceintes Echo.

## 1. Créer la skill (5 minutes, une seule fois)

1. Connectez-vous à la [console Alexa Developer](https://developer.amazon.com/alexa/console/ask) avec le **même compte Amazon** que vos appareils Echo.
2. Cliquez sur **Create Skill** :
   - **Skill name** : `zikPR`
   - **Primary locale** : `French (FR)`
   - **Type of experience** : `Other` → **Custom**
   - **Hosting** : **Provision your own** (votre serveur `peher` héberge déjà l'API !)
   - **Template** : **Start from Scratch** → **Create Skill**.
3. Dans le menu de gauche, allez dans **Interfaces** :
   - Activez **Audio Player** (et optionnellement **Display / PlaybackController** si proposé).
   - Cliquez sur **Save Interfaces**.
4. Dans **Interaction Model → JSON Editor** :
   - Copiez-collez tout le contenu du fichier `alexa/interaction_model_fr.json`.
   - Cliquez sur **Save Model** puis **Build Model** (attendez ~30 s la confirmation).
5. Dans **Endpoint** :
   - Choisissez **HTTPS**.
   - **Default Region** : `https://music.peher.fr/api/alexa`
   - **SSL Certificate Type** : **My development endpoint is a sub-domain of a domain that has a wildcard certificate from a certificate authority** *(valable pour Let's Encrypt)*.
   - Cliquez sur **Save Endpoints**.
6. Dans l'onglet **Test** (en haut) :
   - Passez le sélecteur **Skill testing is enabled in** de `Off` à **Development**.
   - C'est prêt ! Vos enceintes Echo liées à ce compte Amazon reconnaissent immédiatement **« Alexa, demande à ma platine … »**.

## 2. Verrouiller votre Skill ID sur `peher` (recommandé)

Dans **Endpoint** de la console Alexa, copiez **Your Skill ID** (ex. `amzn1.ask.skill.xxxxxxxx-xxxx-...`), puis ajoutez-le dans `/etc/systemd/system/smartpl.service` sur `peher` :

```ini
Environment="SMARTPL_ALEXA_SKILL_ID=amzn1.ask.skill.xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
Environment="SMARTPL_ALEXA_USER=Pat"
```

Puis rechargez le service en `root` :

```bash
systemctl daemon-reload
systemctl restart smartpl
```

## 3. Exemples de commandes vocales

- *« Alexa, ouvre ma platine »*
- *« Alexa, demande à ma platine de jouer Daft Punk »*
- *« Alexa, demande à ma platine de lancer l'album Discovery »*
- *« Alexa, demande à ma platine de lancer la playlist Soirée »*
- *« Alexa, demande à ma platine une ambiance calme / énergique / nocturne / acoustique / focus »*
- *« Alexa, demande à ma platine de jouer mes favoris »*
- *« Alexa, demande à ma platine un album surprise »*
- *« Alexa, demande à ma platine des titres similaires »*
- *« Alexa, demande à ma platine qu'est-ce qui passe »*
- Pendant la lecture : *« Alexa, suivant / précédent / pause / reprendre / lecture aléatoire »*
