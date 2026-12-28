# Arborescence sur iPhone et iPad

La télécommande pilote plusieurs stations Raspberry Pi et Windows depuis le réseau local. Le Mac peut être éteint. La vidéo OMT et NDI circule entre les équipements vidéo. Le téléphone et la tablette échangent uniquement les commandes et les états des stations.

## Prise en main

1. Rejoindre le réseau des stations et autoriser **Réseau local**. Les clients Arborescence doivent déjà être installés et leur service SSH accessible sur le port TCP 22.
2. Choisir la station annoncée sous **Sur le réseau**. Si Bonjour ne traverse pas le réseau, choisir **Ajouter par adresse**, puis indiquer le nom, l’adresse IPv4 ou le nom local et le système.
3. Saisir le compte SSH de la station. Comparer **toute** l’empreinte SHA256 à celle obtenue sur une machine de confiance. Pour les stations déjà associées à la régie Mac avec une clé dédiée, afficher les références dans Terminal avec la commande ci-dessous. En cas de doute, annuler.
4. Toucher **Empreinte vérifiée**, puis saisir le mot de passe du compte SSH. Le code PIN Windows ne convient pas. **Mémoriser sur cet appareil** active la reconnexion avec le trousseau local, accessible seulement après déverrouillage. Chaque iPhone ou iPad s’associe séparément.

Depuis le Mac de régie, cette commande affiche les noms et empreintes des stations déjà vérifiées sans lire les clés privées.

```sh
python3 - <<'PY'
from pathlib import Path
import json, re, subprocess
home = Path.home()
stations = home / "Library/Application Support/Arborescence/stations.json"
for station in json.loads(stations.read_text()):
    uid = station.get("uid", "")
    if re.fullmatch("[0-9a-f]{32}", uid):
        reference = home / ".ssh" / ("arborescence-" + uid + ".host")
        if reference.is_file():
            print(station["name"], flush=True)
            subprocess.run(["ssh-keygen", "-lf", str(reference)], check=True)
PY
```

La connexion mobile nécessite un compte autorisé à se connecter par mot de passe pour exécuter le relais de la station. La clé privée dédiée à la régie Mac n’est jamais importée. Si une station accepte uniquement les clés, cette version mobile ne peut pas s’y connecter. Conserver les protections SSH en place.

## Pendant la conduite

- **RX 1 et RX 2** permettent de choisir l’écran, la source OMT ou NDI, la fenêtre ou le plein écran et la réserve de lecture. La liste des sources vient du client sélectionné. La flèche d’actualisation relance sa détection.
- **SEND** commande la caméra de la station. Choisir la caméra, le format et la cadence, puis les réglages disponibles. Les profils de qualité et la répartition des envois TCP concernent OMT. La station doit annoncer ces options pour pouvoir les utiliser.
- Toucher le nom d’une voie pour afficher son état. Pour modifier son routage, arrêter cette voie avec confirmation. Les réglages caméra compatibles restent ajustables en cours d’émission.
- **Démarrage autonome** mémorise les réceptions en cours sur la station. L’émission caméra reste manuelle. Fermer la télécommande ou changer de station laisse les flux en cours.
- Lors du passage en arrière-plan, les connexions SSH sont fermées. Au retour, les stations mémorisées se reconnectent. Une déconnexion volontaire suspend cette reprise. **Retirer de cet appareil** efface l’association et le mot de passe local.
- **Essayer la démonstration** ouvre deux stations fictives et déconnecte les stations réelles. Les actions de démonstration restent locales.

## Projet Xcode

Ouvrir `Mobile/Arborescence.xcodeproj`, sélectionner le schéma **Arborescence** et choisir un simulateur ou un appareil iOS ou iPadOS 17 ou ultérieur. Pour installer sur un appareil, choisir l’équipe de signature dans Xcode. Conserver `mac/Fleet.swift` à côté du dossier Mobile dans son répertoire mac. Ce fichier partage les messages de commande et la découverte Bonjour avec la régie Mac. Les composants spécifiques à macOS sont exclus de la compilation mobile.

Swift Package Manager résout SwiftNIO et SwiftNIO SSH aux versions consignées dans le projet. En simulation Debug, les arguments de lancement `-demo` et `-demo -send` ouvrent directement les exemples de réception et de capture.

## Diagnostic réseau · 0.6.0

Dans la fiche d’une station connectée, déplier **Diagnostic réseau** pour comparer les annonces visibles sur le mobile avec les sources accessibles aux voies RX de la station. La recherche reprend au retour au premier plan et après un changement de réseau. **Relancer la découverte** permet de refaire le test à la demande.

En OMT, **Tester OMT · TCP 6510** vérifie l’accès depuis le mobile, sans recevoir d’image. Le panneau distingue le nombre de lecteurs, le débit envoyé à l’ensemble des abonnés OMT, les images écartées et le trafic total de la station. En NDI, la bibliothèque fournit le nombre de connexions. Les ports annoncés par Bonjour ne garantissent pas la lecture vidéo.

## Commandes et rafraîchissement

Le bouton de la voie reste au-dessus de ses réglages. La relève des statistiques toutes les deux secondes laisse les commandes disponibles. Un appui pendant cette relève est conservé jusqu’à la réponse du client. L’état **Arrêt en cours…** reste affiché pendant que la station libère la voie. Si l’arrêt reste sans confirmation, vérifier l’état remonté par la station avant de réessayer.

Pour vérifier le comportement hors ligne depuis la racine du dépôt sur Mac, exécuter `bash Mobile/Tests/run.sh`. Le test remplace SSH par un relais local simulé et couvre le double appui, les statistiques, les réponses différées, une commande concurrente, l’erreur et la déconnexion.

## Visionnage dans une autre application

La liste des sources de la télécommande est celle de la station sélectionnée. Un lecteur vidéo ouvert sur l’iPhone ou l’iPad effectue sa propre découverte. Dans **Réglages → Confidentialité et sécurité → Réseau local**, vérifier l’accès du lecteur concerné.

Pour tester une caméra, activer **SEND** et garder l’émission active pendant toute la sélection. **En attente** signifie que l’émetteur attend une demande vidéo. Depuis la version 0.6.0, plusieurs lecteurs OMT peuvent recevoir simultanément la même caméra. Pour isoler une difficulté de débit, essayer un lecteur à la fois, puis les ouvrir ensemble. En NDI, choisir un lecteur compatible avec le format pleine bande passante. Distinguer une source absente de la liste d’une source visible qui reste sans image.
