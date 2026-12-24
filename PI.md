# Arborescence sur Raspberry Pi

La station regroupe deux réceptions et une émission de caméra. Chaque voie propose **OMT** et **NDI** indépendamment. Le choix initial est OMT en **1080p30**. Elle s’utilise au bureau du Pi ou depuis une régie Mac. Pour une première mise en service, choisir une seule réception en fenêtre, puis passer en plein écran après contrôle de l’image.

## Préparer le Pi

Installer sur un Raspberry Pi 4 ou 5 avec bureau, en Ethernet. Python 3.9 minimum. Les dépendances du bureau sont PyQt5, D-Bus et GLib. Avahi sert à découvrir les sources OMT et à publier le nom de la caméra. Le codec utilise le processeur ARM et NEON. Privilégier Raspberry Pi OS 64 bits avec bureau. Le portage sur le système 32 bits du Pi 4 est expérimental.

```sh
sudo apt install git g++ python3-pyqt5 python3-dbus python3-gi avahi-daemon v4l-utils ffmpeg
cd ~/Arborescence
bash build.sh
bash pi/installer.sh
```

Le script crée l’entrée **Arborescence** dans le menu Son et vidéo de l’utilisateur. Il ne modifie ni le démarrage du Pi, ni le mode HDMI. Pour démarrer au terminal depuis la session graphique, lancer `python3 pi_app.py`.

## Activer NDI en option

Le projet fonctionne en OMT sans bibliothèque NDI. Le composant propriétaire NDI est fourni séparément par [NDI](https://ndi.video/for-developers/ndi-sdk/). Après acceptation de ses conditions, utiliser la bibliothèque Linux adaptée au processeur du Pi et au système installé. Pour un Pi 4 avec système 64 bits, vérifier que `dpkg --print-architecture` affiche `arm64` et que `file -L` identifie une bibliothèque ELF AArch64. Le chargeur cherche `build/ndi/libndi.so.6` puis `libndi.so.6` sur le système. Sur Mac, il cherche `/usr/local/lib/libndi.dylib`. La variable `ARBO_NDI_LIBRARY` permet de préciser un chemin absolu de confiance. Relancer la station après installation.

NDI gère le choix des interfaces réseau. La sélection manuelle d’interface et le port TCP 6510 concernent uniquement l’émission OMT. Les deux modes transportent uniquement l’image dans cette application. Pour les formats et les limites, consulter [les essais](ESSAIS.md).

## RECEIVE

1. Activer les sorties des logiciels sources. Sur le Mac, la passerelle se lance par exemple avec `python3 regie.py start duo.json --lan 192.0.2.10`. Remplacer cette adresse par celle de l’interface de test. Utiliser uniquement un réseau de confiance.
2. Cliquer sur **Actualiser les sources**, choisir le protocole sur chaque voie puis le flux voulu. En NDI, on peut saisir le nom complet de la source. En OMT, on peut saisir son adresse avec son port, par exemple `192.0.2.10:6501` et `192.0.2.10:6502`. Pour deux voies Arborescence, prendre deux flux distincts. L’émetteur accepte un seul abonné vidéo par flux.
3. Choisir l’écran du bureau et le mode **Fenêtre** ou **Plein écran**, puis **Recevoir**. Pour deux projections différentes, configurer au préalable le bureau en mode étendu. Repérer les écrans par leur nom dans les réglages du bureau. Une prise HDMI sans écran actif n’apparaît pas comme destination.
4. La touche **F** bascule le mode de la fenêtre vidéo. **Échap** ferme la réception. Pour modifier la source, arrêter la voie puis sélectionner la nouvelle source.

Le lecteur vise les images progressives SDR jusqu’au 1080p60 ou 2160p30. Le récepteur OMT décode VMX1. NDI fournit des pixels BGRX ou BGRA. Il ignore le son. En fonctionnement normal, l’image la plus récente remplace l’ancienne. Pour les sources OMT datées par Arborescence à cadence entière, **Suivre l’horloge** attend quatre images selon l’heure système. Cela représente 133 ms à 30 i/s ou 67 ms à 60 i/s. Cette option suppose des horloges synchronisées et reste désactivée en NDI. La laisser désactivée sur les autres sources. Le compteur indique les images soumises au bureau. La synchronisation réelle des projecteurs dépend aussi du compositeur et des écrans.

En console sans bureau, le banc `receiver.py --kms` permet un essai séparé avec présentation atomique par paire. Voir [les conditions de l’essai](ESSAIS.md). Ne pas lancer deux lecteurs sur une même voie.

## SEND

Sélectionner la caméra USB ou la caméra sur nappe (CSI), son interface IP et le profil. Commencer en 1080p30. Les choix 480p, 720p et 1080p vont de 24 à 60 i/s. Le 2160p propose 24, 25 ou 30 i/s. Réduire la définition si nécessaire. **Émettre** annonce la source NDI ou publie le service OMT sur le port TCP 6510. Le texte « En attente » indique que la source est annoncée. La capture débute à l’abonnement d’un récepteur vidéo. Le compteur d’envoi apparaît pendant la transmission.

**Tout récepteur ayant accès à la source peut s’abonner à la caméra annoncée.** Utiliser un réseau de confiance et cliquer sur **Arrêter** après usage. La station ne fait aucun enregistrement. L’image seule est transmise. Les profils proposés ne sont pas tous disponibles sur chaque caméra. Si la capture échoue, vérifier `v4l2-ctl --list-formats-ext -d /dev/video0` en adaptant le numéro, ou `rpicam-vid --list-cameras` sur les systèmes récents.

Sur la caméra IMX477 du Pi testé, le mode capteur 4 056 × 2 160 est annoncé à 19,58 i/s au maximum. Le choix 2160p30 reste proposé pour les autres matériels. Vérifier la cadence réelle et la définition native de chaque caméra.

La caméra CSI peut se présenter en V4L2 sur Bullseye ou via les outils libcamera / rpicam sur un système récent. Les webcams UVC passent par FFmpeg. Une caméra ne peut pas toujours être ouverte simultanément par plusieurs programmes.

## Depuis un Mac Apple Silicon

Ouvrir **Regie.command** dans le dossier du projet. Au premier lancement, Xcode compile l’interface SwiftUI. Saisir le compte et l’adresse du Pi dans Terminal puis s’authentifier par SSH. L’application lance sa propre session sur le Pi. Fermer au préalable la station locale si elle utilise les mêmes flux. Aucune commande d’administration n’est exposée sur un port web.

La régie présente les écrans accessibles, les flux découverts, les choix de caméra et l’état du Pi. Sans session graphique accessible, la liste des écrans reste vide et l’émission de la caméra reste possible. Lancer une régie par Pi. Fermer la régie coupe les voies qu’elle a ouvertes.

## Diagnostic

- `bash pi/power.sh` affiche toutes les deux secondes la température, la fréquence et les limitations actives. Les bits historiques de `get_throttled` restent mémorisés jusqu’au redémarrage. Un historique seul ne signale pas une sous-tension en cours.
- `python3 tests/pi_speed.py` mesure la décompression de la même image en mémoire, sans réseau ni fenêtre. C’est une mesure de capacité CPU, pas une mesure de projection.
- `python3 tests/desktop.py` lance deux réceptions locales et vérifie les fenêtres virtuelles, sans utiliser les prises HDMI.
- `python3 tests/camera_local.py /dev/video0` ouvre explicitement la caméra et contrôle 150 images sur 127.0.0.1, sans annonce réseau ni sauvegarde.
