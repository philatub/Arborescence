# Bureaux LAN

[![Icône de Bureaux LAN](BureauxLAN.png)](BureauxLAN.icns)

L’application Mac ouvre le bureau d’une station depuis **Voir l’écran**, sans démarrer le moteur vidéo. La même commande apparaît dans la fiche de la régie quand le profil de bureau est installé. La fermeture d’Arborescence sur le Mac laisse les bureaux accessibles. Quitter Bureaux LAN ferme ses tunnels. Sur Windows, fermer la fenêtre de la station vidéo arrête les flux.

## Utilisation

1. Ouvrir Bureaux LAN dans Applications, choisir le poste et cliquer sur **Voir l’écran**.
2. Sur un Pi équipé de WayVNC, utiliser le compte de la session graphique dans VNC Viewer. Sur le PC équipé de TightVNC, utiliser le mot de passe VNC dédié dans Partage d’écran.
3. **Fermer le tunnel** coupe le partage du poste sélectionné. Les commandes vidéo et les autres bureaux restent disponibles.

Si le poste est hors ligne, vérifier son nom local, l’ouverture du bureau, le service SSH et les règles de filtrage du Mac. En cas d’alerte sur l’identité d’un hôte, vérifier la clé sur le poste concerné avant de remplacer sa référence. Le mot de passe VNC et les clés privées restent hors du dépôt.

## Préparation

Compiler depuis la racine du projet avec `bash mac/Bureaux/build.sh`. Le script crée `build/Bureaux LAN.app`. La variable `BUREAUX_SIGN_IDENTITY` sélectionne l’identité de signature. À défaut, la signature est ad hoc. Installer le paquet dans Applications. La configuration des clients est distincte de la compilation.

L’application utilise l’[icône macOS](BureauxLAN.icns) fournie dans ce dossier. Après modification du [dessin Swift](Icon.swift), exécuter `bash mac/Bureaux/build.sh --regenerate-icon` pour recréer les dix formats, l’aperçu PNG et l’application.

Le fichier local `~/Library/Application Support/Bureaux LAN/clients.json` contient une liste de profils. Exemple fictif pour un Pi et un PC dont les noms sont résolus sur le LAN.

```json
[
  {"id":"00000000000000000000000000000001","name":"Pi jardin","host":"pi-jardin.local","user":"regie","port":15901,"viewer":"realvnc"},
  {"id":"00000000000000000000000000000002","name":"PC cour","host":"pc-cour.local","user":"regie","port":15902,"viewer":"apple"}
]
```

Chaque identifiant reprend les 32 caractères hexadécimaux de la station. Le fichier vide `<id>.bureau` placé à côté de la liste permet à la régie d’ouvrir ce profil. Les ports locaux doivent être distincts. L’utilitaire utilise `~/.ssh/bureau-<id>` pour sa clé et `~/.ssh/bureau-<id>.host` pour la clé publique du serveur vérifiée, enregistrée sous l’alias `bureau-<id>`. Le pilotage vidéo emploie une autre paire de fichiers avec le préfixe `arborescence-`.

La connexion VNC passe par SSH. Sur chaque client, limiter le serveur VNC à `127.0.0.1:5998`, maintenir l’authentification et n’autoriser que le transfert vers cette destination pour la clé de bureau. Vérifier le profil privé et la portée réseau des autorisations SSH. Aucun service VNC supplémentaire ne doit écouter sur le LAN. Le port local de chaque tunnel appartient au processus SSH lancé par l’utilitaire avant l’ouverture du lecteur.
