# Arborescence sur Raspberry Pi

La station regroupe deux réceptions et une émission de caméra. Chaque voie propose **OMT** et **NDI** indépendamment. Le choix initial est OMT en **1080p30**. Elle s’utilise au bureau du Pi ou depuis une régie Mac. Pour une première mise en service, choisir une seule réception en fenêtre, puis passer en plein écran après contrôle de l’image.

## Préparer le Pi

Installer dans `~/Arborescence` sur un Raspberry Pi 4 ou 5 avec un bureau Wayland en Ethernet. Activer SSH et ouvrir la session graphique du compte qui servira à la régie. Python 3.9 minimum. Les dépendances du bureau sont PyQt5, D-Bus et GLib. Avahi sert à découvrir les sources OMT et à publier le nom de la caméra. Le codec utilise le processeur ARM et NEON. Privilégier Raspberry Pi OS 64 bits avec bureau. Le portage sur le système 32 bits du Pi 4 est expérimental.

```sh
sudo apt install git g++ python3-pyqt5 python3-dbus python3-gi avahi-daemon v4l-utils ffmpeg qtwayland5 wlr-randr libwayland-dev libwayland-bin wayland-protocols libdrm-dev python3-picamera2
cd ~/Arborescence
bash build.sh
bash pi/build-wayland.sh
bash pi/installer.sh
```

Le script installe un service utilisateur nommé `arborescence.service`. Il attend la session graphique Wayland et annonce la station par Avahi. Ouvrir **Arborescence** dans le menu Son et vidéo du Pi affiche le panneau du lecteur actif. Fermer ce panneau le masque. Pour les démarrages sans clavier, le bureau doit ouvrir automatiquement la session de ce compte.

Pour afficher aussi le panneau à chaque démarrage du service, depuis le dossier d’installation standard `~/Arborescence`, exécuter les commandes suivantes dans la session du Pi.

```sh
install -m 600 pi/arborescence-panel.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now arborescence-panel.service
```

Le panneau attend le moteur et utilise sa connexion locale. Il n’ouvre aucune caméra. Pour retrouver le fonctionnement en arrière-plan, utiliser `systemctl --user disable --now arborescence-panel.service`.

## Plein écran accéléré sur Pi 4

Pour le système Trixie arm64 avec bureau Wayland, utiliser deux écrans étendus configurés en 1 920 × 1 080 à 60 Hz, échelle 1. Installer les dépendances suivantes et compiler depuis le dépôt.

```sh
sudo apt install libwayland-dev libwayland-bin wayland-protocols libdrm-dev qtwayland5 python3-picamera2
bash build.sh
bash pi/build-wayland.sh
python3 -m unittest discover -s tests
```

Le module Wayland utilise des tampons DMA-BUF issus du tas CMA du Pi. Il sélectionne les sorties par leur nom HDMI. La bibliothèque VMX est fixée à la révision indiquée dans `build.sh`. Le test `test_exact_planes` contrôle les trois plans du décodeur OMT 1080p par rapport à la sortie UYVY de référence. Le récepteur NDI demande le format natif le plus rapide au SDK et réorganise les octets UYVY pour l’affichage NV16.

En plein écran direct, la cadence affichée provient des notifications de présentation du compositeur. En fenêtre, la cadence correspond aux images soumises à Qt. Les formats incompatibles et les autres tailles d’écran reviennent au rendu Qt. La variable `ARBO_QT_ONLY=1` désactive le rendu direct. La touche F du mode direct relance la voie en fenêtre. Les horloges de balayage des deux HDMI restent indépendantes.

La capture CSI 1080p30 emprunte le tampon YUV420 de Picamera2 pendant l’encodage. La variable `ARBO_CAMERA_PIPE=1` permet le passage par rpicam-vid en l’absence de profil CSI explicite et de réglages manuels. Sur les webcams, la station contrôle les modes discrets V4L2 et privilégie MJPEG lorsqu’il est proposé au format demandé. Le pilote et le capteur peuvent encore réduire la cadence réelle.

## Activer NDI en option

Le projet fonctionne en OMT sans bibliothèque NDI. Le composant propriétaire NDI est fourni séparément par [NDI](https://ndi.video/for-developers/ndi-sdk/). Après acceptation de ses conditions, utiliser la bibliothèque Linux adaptée au processeur du Pi et au système installé. Pour un Pi 4 avec système 64 bits, vérifier que `dpkg --print-architecture` affiche `arm64` et que `file -L` identifie une bibliothèque ELF AArch64. Le chargeur cherche `build/ndi/libndi.so.6` puis `libndi.so.6` sur le système. Sur Mac, il cherche `/usr/local/lib/libndi.dylib`. La variable `ARBO_NDI_LIBRARY` permet de préciser un chemin absolu de confiance. Relancer la station après installation.

NDI gère le choix des interfaces réseau. La sélection manuelle d’interface et le port TCP 6510 concernent uniquement l’émission OMT. Les deux modes transportent uniquement l’image dans cette application. Pour les formats et les limites, consulter [les essais](ESSAIS.md).

Sur Raspberry Pi 4 Model B, Arborescence privilégie le TCP simple pour toutes les émissions NDI de la station. Le SDK conserve la compression automatique. La [configuration NDI](https://docs.ndi.video/all/developing-with-ndi/sdk/configuration-files) est propre au processus de la station. Elle désactive en émission les options `rudp`, `tcp` (multi-TCP) et `unicast` (UDP avec correction d’erreurs). Le TCP simple reste disponible. Les réglages de réception restent ceux du SDK.

Si `NDI_CONFIG_DIR` est déjà défini ou si `~/.ndi/ndi-config.v1.json` existe, la station respecte la configuration de l’utilisateur. Pour rétablir les choix du SDK, définir `ARBO_NDI_TRANSPORT=default` dans l’environnement du service et le relancer hors exploitation. Le champ `ndiSendPolicy` de la réponse à `status` indique la politique demandée par la station (`tcp` ou `default`). Il ne décrit pas une connexion réseau observée.

## RECEIVE

1. Activer les sorties des logiciels sources. Sur le Mac, la passerelle se lance par exemple avec `python3 regie.py start duo.json --lan 192.0.2.10`. Remplacer cette adresse par celle de l’interface de test. Utiliser uniquement un réseau de confiance.
2. Cliquer sur **Actualiser les sources**, choisir le protocole sur chaque voie puis le flux voulu. En NDI, on peut saisir le nom complet de la source. En OMT, on peut saisir son adresse avec son port, par exemple `192.0.2.10:6501` et `192.0.2.10:6502`. Pour deux voies Arborescence, prendre deux flux distincts. L’émetteur accepte un seul abonné vidéo par flux.
3. Choisir l’écran du bureau et le mode **Fenêtre** ou **Plein écran**, puis **Recevoir**. Pour deux projections différentes, configurer au préalable le bureau en mode étendu. Repérer les écrans par leur nom dans les réglages du bureau. Une prise HDMI sans écran actif n’apparaît pas comme destination.
4. La touche **F** bascule le mode de la fenêtre vidéo. **Échap** ferme la réception. Pour modifier la source, arrêter la voie puis sélectionner la nouvelle source.

Le lecteur vise les images progressives SDR jusqu’au 1080p60 ou 2160p30. Le récepteur OMT décode VMX1. En NDI, le lecteur utilise UYVY en plein écran direct et BGRX ou BGRA avec Qt. Le son est ignoré. La [réserve de réception](README.md#réserve-de-réception-en-omt-et-ndi) est indépendante pour chaque voie en fenêtre ou en plein écran. À 30 i/s, les quatre modes fixes visent 0, 33, 67 et 133 ms. Les anciennes configurations avec suivi de l’horloge utilisent le mode Sécurisé (4 images). Le mode Adaptatif ajuste la réserve de 1 à 6 images, soit 33 à 200 ms à cette cadence, sur l’horloge locale de la sortie. Pour caler plusieurs sorties avec Horloge OMT, choisir la même réserve fixe de 1, 2 ou 4 images.

Sur deux sorties 60 Hz en plein écran direct, choisir la même réserve non nulle et activer **Horloge Arborescence** sur les deux flux OMT 1080p30 issus de la même horloge. La station vise alors la date de la source augmentée de la réserve. Le transport et le décodage consomment une partie de ce délai. Les horloges doivent être synchronisées. En NDI, chaque sortie suit sa propre cadence locale.

En mode horodaté OMT, la station compare les présentations qui partagent la même échéance. Par groupes de 12 paires, elle peut retarder la voie régulièrement en avance de 0 à 12 ms en plus de la réserve choisie. Le réglage se réinitialise à l’arrêt d’une voie. `ARBO_NO_PHASE=1` désactive cette correction relative pour les comparaisons. Les deux sorties ne disposent pas d’un verrouillage matériel commun du balayage.

En console sans bureau, le banc `receiver.py --kms` permet un essai séparé avec présentation atomique par paire. Voir [les conditions de l’essai](ESSAIS.md). Ne pas lancer deux lecteurs sur une même voie.

## SEND

Sélectionner la caméra USB ou la caméra sur nappe (CSI), son interface IP et le profil. Commencer en 1080p30. Les modes disponibles dépendent du périphérique. Le 2160p reste limité à 30 i/s. Sur le Mac, [les réglages de capture](README.md#piloter-une-capture-depuis-la-régie-mac) sont accessibles depuis la fiche de la station. Réduire la définition si nécessaire. **Émettre** annonce la source NDI ou publie le service OMT sur le port TCP 6510. Le texte « En attente » indique que la source est annoncée. La capture débute à l’abonnement d’un récepteur vidéo. Le compteur d’envoi apparaît pendant la transmission.

**Tout récepteur ayant accès à la source peut s’abonner à la caméra annoncée.** Utiliser un réseau de confiance et cliquer sur **Arrêter** après usage. La station ne fait aucun enregistrement. L’image seule est transmise. Les profils proposés ne sont pas tous disponibles sur chaque caméra. Si la capture échoue, vérifier `v4l2-ctl --list-formats-ext -d /dev/video0` en adaptant le numéro, ou `rpicam-vid --list-cameras` sur les systèmes récents.

Sur la caméra IMX477 du Pi testé, le mode capteur 4 056 × 2 160 est annoncé à 19,58 i/s au maximum. Le choix 2160p30 reste proposé pour les autres matériels. Vérifier la cadence réelle et la définition native de chaque caméra.

La caméra CSI peut se présenter en V4L2 sur Bullseye ou via les outils libcamera / rpicam sur un système récent. Les webcams UVC passent par FFmpeg. Une caméra ne peut pas toujours être ouverte simultanément par plusieurs programmes.

## Piloter plusieurs Pi depuis le Mac

Ouvrir **Arborescence** dans Applications. Pour reconstruire la régie avec Xcode sur un Mac Apple Silicon, exécuter `bash mac/compile.sh` puis copier `build/Arborescence.app` dans Applications. Le script historique `Regie.command` ouvre aussi l’application installée.

**Signature des mises à jour.** Sur le Mac de compilation, sélectionner une identité Apple Development valide et conserver la même pour les versions successives. Relever son empreinte avec `security find-identity -v -p codesigning`. Remplacer le texte entre guillemets avant d’exécuter la commande de configuration à la racine du dépôt.

```sh
git config --local arborescence.signingIdentity "EMPREINTE DE L’IDENTITÉ"
bash mac/compile.sh
codesign --verify --deep --strict --verbose=2 build/Arborescence.app
```

Le réglage reste local au dépôt. La variable d’environnement `ARBO_SIGN_IDENTITY` a priorité pour une compilation ponctuelle. Sans identité configurée, la signature ad hoc reste disponible pour le développement et dépend du contenu du paquet. Une mise à jour du seul lecteur Pi peut alors changer l’identité reconnue par les contrôles d’accès réseau. Si le certificat configuré manque, la signature échoue. Vérifier les autorisations du réseau local et du pare-feu lors du premier lancement signé.

1. Autoriser l’accès au réseau local si macOS le demande. Les Pi équipés du service publient une annonce Bonjour `_arborescence._tcp` sur leur réseau local. Le bouton **Ajouter une station** permet également la saisie manuelle d’un nom d’hôte ou d’une adresse IPv4.
2. Sélectionner la station trouvée, la nommer, renseigner **Compte SSH** et **Mot de passe** puis cliquer sur **Ajouter et connecter**. Au premier contact, contrôler l’empreinte de l’hôte avant de lui faire confiance. Avec une clé SSH déjà opérationnelle, laisser le mot de passe vide.
3. **Vue générale** affiche les compteurs par station et permet de démarrer ou d’arrêter des réceptions. Les débits englobent le trafic des interfaces réseau du Pi hors boucle locale. Le compteur d’images écartées en mode direct reflète les tampons et la présentation. Il ne mesure pas toutes les pertes réseau.
4. Dans **Sources vidéo**, cliquer sur **Actualiser** puis affecter une source à une voie libre. La **Matrice de routage** permet aussi de saisir une adresse OMT ou le nom complet d’une source NDI. Choisir le HDMI par son nom. Donner un nom à chaque projecteur si nécessaire.
5. Dans **Synchronisation**, activer l’horloge sur les voies compatibles avant de les lancer. **Lancer les réceptions** envoie les ordres aux voies prêtes des stations en ligne. Les départs ne sont pas atomiques. La correction automatique concerne les deux sorties d’une même station. Elle ne verrouille pas le balayage entre plusieurs Pi.
6. Dans **Configurations**, enregistrer les affectations sous un nom distinct. Le rappel remplit les réglages des voies libres sans lancer de caméra ni remplacer une voie active. Les stations et configurations sont enregistrées dans `~/Library/Application Support/Arborescence` sur le Mac.
7. Cliquer sur une station pour accéder aux deux commandes **RECEIVE**, à **SEND** et aux **Réglages du Pi**. Le crayon permet de corriger les coordonnées de connexion, par exemple si le réseau a changé.

Le compte et l’adresse restent mémorisés. Le champ sécurisé transmet le mot de passe à OpenSSH pour la connexion en cours. Les configurations ne contiennent aucun mot de passe. Une connexion SSH du même compte peut être réutilisée pendant deux minutes après sa fermeture. La reconnexion automatique fonctionne lorsqu’une clé ou une connexion existante le permet. Sinon, cliquer sur **Connecter** et saisir le mot de passe dans la régie. Si la connexion automatique est cochée, une panne réseau temporaire pendant une tentative manuelle déclenche aussi une reprise sans mot de passe. Les refus d’authentification et les erreurs de vérification de l’hôte suspendent les tentatives.

## Autonomie et réglages

Une fermeture de la régie laisse le lecteur actif, y compris la publication d’une caméra en cours. Cliquer sur **Arrêter** avant de quitter pour interrompre une voie. La source vidéo doit continuer à émettre. Si le Mac produit les images, garder le logiciel source et l’émetteur en marche.

Pour restaurer les réceptions après relance du service, lancer les voies puis choisir **Réglages du Pi → Mémoriser les réceptions actives**. Les destinations sont identifiées par le nom HDMI. Le lecteur attend les écrans et réessaie les sources mémorisées indisponibles. **Effacer le rappel** désactive le démarrage automatique des voies. La caméra ne fait jamais partie de ce rappel. Les réglages du Pi sont dans `~/.config/arborescence`. Chaque station doit avoir son propre identifiant, notamment si l’on duplique des SSD.

- **Sorties HDMI** propose les modes annoncés par chaque écran, une fois les réceptions arrêtées. Confirmer sous 25 secondes ou le mode précédent sera rétabli. Un changement confirmé vaut pour la session graphique. Les réglages de démarrage du bureau restent inchangés.
- **Réseau Ethernet** prépare le profil IPv4 de NetworkManager en DHCP ou en adressage manuel. Les modifications portent sur le profil enregistré et prennent effet à la prochaine reconnexion. Vérifier les adresses avant d’enregistrer. L’action dépend des droits du compte sur le Pi.
- **Mettre à jour** réinstalle le lecteur inclus dans la régie sur une station 0.3 déjà préparée. La mise à jour nécessite les outils de compilation, les sources VMX locales et les dépendances Wayland. Les fichiers de la version précédente sont archivés dans `~/.local/state/arborescence`. Les mises à jour du système et du SDK NDI restent distinctes.

Pour vérifier le service, utiliser `systemctl --user status arborescence` et `journalctl -b _SYSTEMD_USER_UNIT=arborescence.service`. La commande `systemctl --user disable --now arborescence` arrête les flux et désactive le lancement automatique. Ouvrir à nouveau le panneau local ou connecter la régie peut relancer le service.

## Diagnostic

- `bash pi/power.sh` affiche toutes les deux secondes la température, la fréquence et les limitations actives. Les bits historiques de `get_throttled` restent mémorisés jusqu’au redémarrage. Un historique seul ne signale pas une sous-tension en cours.
- `python3 tests/pi_speed.py` mesure la décompression de la même image en mémoire, sans réseau ni fenêtre. C’est une mesure de capacité CPU, pas une mesure de projection.
- `python3 tests/desktop.py` lance deux réceptions locales et vérifie les fenêtres virtuelles, sans utiliser les prises HDMI.
- `python3 tests/camera_local.py /dev/video0` ouvre explicitement la caméra et contrôle 150 images sur 127.0.0.1, sans annonce réseau ni sauvegarde.
