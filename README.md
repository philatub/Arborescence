# Arborescence

**Branche expérimentale Vulkan** · [Banc de réception OMT et NDI](experimental/vulkan/README.md) et [mesures Pi 4 et Intel](experimental/vulkan/MESURES.md). [Rendu plein écran et comparaison avec Direct3D 11](experimental/vulkan/AFFICHAGE.md). [Émission caméra Vulkan et essais de réception optimisée](experimental/vulkan/CAMERA.md). Les réglages initiaux restent Auto en réception et Direct en émission. La branche est indépendante de la version stable 0.6.0.

Prototype libre de vidéoprojection distribuée. Un Mac publie des images indépendantes en OMT. Un Raspberry Pi reçoit une ou deux voies en Ethernet et les présente en HDMI. L’objectif final est de desservir huit projecteurs en 1 920 × 1 080 progressif à 60,000 images/s, en SDR BT.709.

**Le prototype démarre en 1080p30.** Avec deux écrans 1080p60 et une liaison entièrement filaire, le Pi 4 a présenté deux mires détaillées OMT puis NDI à 30 i/s pendant 30 s via DMA-BUF. Avec deux entrées OMT et le retour caméra CSI en OMT, le Pi a tenu 30 i/s sur les trois flux pendant deux minutes. Le lecteur peut ajuster le décalage relatif des deux sorties sur les sources OMT horodatées par Arborescence. La validation longue durée et la mesure optique restent à faire. Les essais ont repris après une interruption du stockage USB dont la cause reste indéterminée. [Mesures et protocole](ESSAIS.md).

## Version expérimentale 0.7.1 · Multiview Metal

Les régies Mac, iPhone et iPad portent le numéro de compilation 43. Les stations Windows et Raspberry Pi annoncent la version 0.7.1. Les applications mobiles restent des télécommandes.

Dans la régie Mac, démarrer les deux émissions en 3 840 × 2 160 à 15 i/s progressif, puis ouvrir **Multiview → Actualiser**. Choisir le protocole et la source de chaque voie, puis **Ouvrir l’aperçu**. Le bouton d’agrandissement isole une voie sans couper la seconde. **Arrêter l’aperçu** libère les lecteurs du Mac et laisse les stations émettre.

La 0.7.1 répartit le décodage VMX sur les cœurs Apple silicon. Le profil TCP adaptatif de Windows utilise des échéances par image et tient compte de la taille des segments TCP. Sur le Pi, le miroir Vulkan en NDI 4K15 libère plus tôt les tampons CSI. [Mesures sur les deux caméras et choix du réglage TCP](experimental/vulkan/OPTIMISATIONS.md) · [Détail des trois essais](experimental/vulkan/multiview-optimisations.tsv)

[Mode d’emploi et mesures initiales de la 0.7.0](experimental/vulkan/MULTIVIEW.md) · [Détail par minute](experimental/vulkan/multiview.tsv)

## Diffusion et diagnostic réseau

**Une caméra OMT, plusieurs lecteurs.** Activer SEND puis choisir la même source sur chaque lecteur. La station capture et compresse chaque image une seule fois. La passerelle Mac utilise le même principe. Chaque connexion TCP transmet sa propre copie du flux compressé. Deux lecteurs à 80 Mbit/s chacun demandent donc environ 160 Mbit/s au départ de la station, hors surcoût réseau. Les 24 connexions TCP possibles par émetteur incluent les sessions de métadonnées. Le nombre de lecteurs utilisables dépend de la liaison et des machines.

Chaque lecteur dispose de sa propre file. Si un lecteur ralentit, l’émetteur termine le paquet commencé et privilégie les images récentes. La file conserve normalement une image en attente. En capture Windows jusqu’à 1080 lignes à partir de 25 i/s, elle peut absorber trois images rapprochées. À la reprise, les images en attente depuis plus de 65 ms sont écartées au profit d’une image plus récente. Une écriture bloquée plus de cinq secondes entraîne la fermeture de cette connexion lors de la publication suivante.

**Dans la fiche d’une station connectée**, déplier **Diagnostic réseau**. Le panneau affiche les sources OMT et NDI visibles depuis la régie. Les listes de sélection des entrées RX proviennent, elles, de la station. Les deux points de vue permettent de repérer une différence de découverte entre le Wi-Fi et le réseau filaire.

- **SSH · TCP 22** indique que le pilotage répond. **Tester OMT · TCP 6510** vérifie la connexion à la station pendant une émission OMT, sans abonnement vidéo. Une connexion réussie ne valide pas le décodage. Pour NDI, le panneau indique les ports annoncés, sans tester le transport vidéo.
- **Lecteurs de la caméra** compte les abonnements vidéo OMT ou les connexions rapportées par la bibliothèque NDI. Le **trafic sortant de la station** couvre les applications de la machine.
- **OMT · total envoyé** additionne les débits des écritures TCP terminées pour les abonnés actifs, en-têtes OMT compris. La mesure commence après environ une seconde. Elle exclut les en-têtes IP et TCP, les retransmissions et les connexions déjà fermées. **Images écartées en attente** compte les images abandonnées dans les files des abonnés actifs. Une même image peut être comptée pour plusieurs abonnés.
- **Relancer la découverte** relit les annonces vidéo. La découverte des stations repart aussi lors du retour au premier plan, d’un changement de réseau ou d’une erreur de recherche Bonjour. L’identité SSH enregistrée reste vérifiée.

[Protocole et résultats des essais sur deux lecteurs](ESSAIS.md#diffusion-omt-et-ndi-sur-deux-lecteurs-en-060)

## Télécommande iPhone et iPad

La [régie mobile](Mobile/README.md) pilote les deux réceptions et l’émission caméra des clients Raspberry Pi et Windows via SSH. Elle découvre les stations par Bonjour et fonctionne sans le Mac. Les flux vidéo restent sur les stations.

## Régie Mac et stations autonomes

La régie SwiftUI découvre les Pi par Bonjour. Chaque station dispose de deux réceptions, d’une émission caméra et d’un service utilisateur indépendant. La matrice prépare les affectations, les configurations mémorisent les choix et la vue générale suit les stations en ligne. La passerelle Syphon et le superviseur OSC demeurent des outils séparés.

La régie se reconnecte en SSH aux stations dont la connexion automatique est activée. Après une coupure, elle réessaie après 4, 8, 16 et 32 secondes, puis toutes les minutes. Une déconnexion volontaire suspend les tentatives. Une erreur de clé ou d’identifiants demande une vérification. Pour les stations équipées de clés dédiées, la régie peut remplacer l’adresse IPv4 initiale par le nom local après vérification de la station.

Après une coupure, laisser la reconnexion automatique active. **Annuler la reconnexion** suspend les essais. Si la régie affiche un délai dépassé, vérifier le nom local de la station et l’accès réseau d’Arborescence via SSH vers ce poste sur TCP 22. Une erreur de clé demande une vérification de l’identité de la station avant toute nouvelle association. Le [contrôle de reconnexion](ESSAIS.md#reconnexion-ssh-de-la-régie-mac-050) décrit les essais avec deux stations et le diagnostic local facultatif.

Pour afficher le bureau sans lancer la régie, utiliser [Bureaux LAN](mac/Bureaux/README.md). Le bouton **Voir l’écran** ouvre le même profil depuis la fiche station.

## Piloter une capture depuis la régie Mac

À partir de la version 0.6.0 sur le Mac et la station, ouvrir **Stations → Flux vidéo → SEND · Capture**. Après branchement, cliquer sur **Actualiser**. Choisir la source, puis **Définition et format** et **Cadence**. Le format décrit la liaison entre le périphérique et la station. Le choix OMT ou NDI concerne l’envoi sur le réseau. À définition identique, la cadence disponible peut changer entre MJPEG et YUYV422.

- Sur le Pi, les caméras CSI utilisent les capacités de Picamera2. Les modes de sortie sont calculés à partir des modes du capteur. Pour les périphériques USB, la station lit les modes discrets et les réglages V4L2.
- Sur Windows, les cadences proposées sont des valeurs usuelles dans les plages DirectShow et leurs bornes. Une plage annoncée ne garantit pas la cadence réelle. Vérifier le compteur pendant l’émission avec un récepteur connecté.
- Les limites de la station sont de 60 i/s jusqu’à 1920 × 1080 et de 30 i/s au-delà, jusqu’à 3840 × 2160. En cas d’échec de la détection, les profils de secours sont signalés dans la fiche.

Les réglages d’image dépendent du pilote. Un changement de source efface les corrections de la source précédente. Avant émission, préparer les valeurs puis cliquer sur **Émettre**. Pendant une émission, cliquer sur **Appliquer** pour transmettre les corrections à la prochaine image. En l’absence d’abonné, les corrections restent en attente. Un pilote peut refuser un réglage lorsque l’entrée est occupée. Pour changer le profil de capture, arrêter l’émission. Les corrections envoyées à un périphérique USB peuvent y rester après l’arrêt.

Le réglage manuel de la pose ou du gain CSI coupe l’exposition automatique. La durée d’une image borne le temps de pose. À 30 i/s, le maximum théorique est de 33 333 µs. La valeur réellement possible dépend du capteur. Les configurations du Mac mémorisent la source, le profil et les corrections. Le rappel autonome des stations reste réservé aux réceptions.

La régie demande les capacités et envoie les réglages par la session SSH de la station. La vidéo circule directement entre émetteur et récepteur. Les commandes OSC du superviseur Mac décrites plus bas restent limitées au choix noir, source et mire.

## Qualité et débit de la caméra

Dans **Stations → Flux vidéo → SEND · Capture**, choisir le format d’entrée, la cadence et l’échantillonnage YUV avant d’émettre. La station Pi ou Windows propose aussi ces choix en local. Pour changer le profil, arrêter la voie SEND. La source apparaît sur le réseau dès l’activation. La caméra ne démarre qu’à la connexion d’un récepteur.

- **OMT** propose LQ (économique), SQ (standard par défaut) et HQ (haute qualité). En UHD 15 i/s, les cibles respectives sont de 52,4, 78,6 et 157,3 Mbit/s. La taille dépend du contenu. Sur une image peu détaillée, le codec peut atteindre sa limite de qualité avant la cible.
- **Threads → Auto** utilise jusqu’à quatre threads VMX au-delà du 1080p et deux aux définitions inférieures ou égales. Les réglages manuels vont de un à quatre. Les lecteurs partagent le même paquet compressé pendant que VMX traite l’image suivante.
- **YUV** désigne l’entrée de l’encodeur. Sur une caméra CSI compatible, choisir 4:2:0 (YUV420) ou 4:2:2 (UYVY-CSI). La régie adapte le format au choix YUV à définition et cadence égales. Sur le Pi, sélectionner le format correspondant dans **Définition**. Les formats USB 4:2:2 reconnus peuvent être transmis en 4:2:2 ou sous-échantillonnés en 4:2:0. Le mode MJPEG reste en 4:2:0.
- **NDI** utilise la compression automatique de la bibliothèque standard. Dans **RECEIVE**, choisir **Principal** pour la projection ou **Aperçu** pour demander une version allégée à la source. La définition de l’aperçu dépend de l’émetteur. Ce réglage est indépendant de la réserve de réception. Sur Pi 4 Model B, la station privilégie le [TCP simple en émission](PI.md#activer-ndi-en-option). Pour la caméra CSI IMX477 en UHD 15 i/s, les [essais sur Ethernet Gigabit](ESSAIS.md#ndi-uhd-sur-pi-4-après-changement-de-transport) donnent les meilleurs résultats en UYVY-CSI 4:2:2.

Les compteurs apparaissent après deux secondes d’envoi. En OMT, le débit est celui des images VMX encodées hors en-têtes. Le rapport compare les octets YUV en entrée aux octets VMX sur la même période. Le compteur réseau de la station englobe tout le trafic émis. Le SDK NDI standard ne donne pas ici la taille des images compressées. En CSI, les numéros de séquence manquants indiquent les pertes en amont de l’émission. En l’absence de numéros, la station estime le déficit à partir de la cadence demandée et du temps écoulé. Ces données repartent de zéro à chaque abonnement et ne mesurent pas les pertes du lecteur. Voir les [mesures UHD sur Pi 4](ESSAIS.md#pi-4--capture-uhd-15-is-en-050).

### Émission OMT sous Windows en UHD à 15 i/s

Sur une station Windows mise à jour, arrêter **SEND**, choisir **OMT**, **3840 × 2160** à **15 i/s** et régler **Envoi TCP**. En **Automatique**, l’envoi réseau HQ répartit les écritures par blocs de 16 Kio. Les qualités SQ et LQ restent en direct. La boucle locale utilise toujours l’envoi direct. Les choix explicites **Direct**, **32 Kio**, **16 Kio** et **8 Kio** permettent de comparer le comportement sur une autre liaison. Les variables de test de la station sont décrites dans le [guide Windows](windows/LISEZ-MOI.txt).

Avec un seul abonné, la régie affiche le mode actif, l’aller-retour TCP estimé, la proportion d’octets retransmis et les épisodes d’expiration cumulés depuis la connexion du lecteur. Une retransmission ne signifie pas nécessairement qu’une image manque. L’aller-retour TCP ne mesure pas la latence caméra-écran. Voir les [mesures comparatives](ESSAIS.md#mesures-tcp-sur-la-station-windows).

## Réserve de réception en OMT et NDI

Dans **Synchronisation** ou sur chaque voie **RECEIVE**, arrêter la voie, choisir la latence puis relancer la réception. Le réglage fait partie des configurations de la régie et des réceptions mémorisées pour le démarrage autonome. La version 0.3.2 ou ultérieure est nécessaire sur chaque station.

| Mode | Réserve | Source à 30 i/s | Source à 60 i/s |
|---|---:|---:|---:|
| Ultra Low Latency | 0 image | 0 ms | 0 ms |
| Live | 1 image | 33,33 ms | 16,67 ms |
| Synchronisé | 2 images | 66,67 ms | 33,33 ms |
| Sécurisé | 4 images | 133,33 ms | 66,67 ms |
| Adaptatif | 1 à 6 images | 33 à 200 ms | 17 à 100 ms |

**Adaptatif** apparaît sur les stations qui annoncent cette fonction à la régie. Chaque récepteur augmente sa réserve si les images arrivent par rafales, puis la réduit progressivement quand les arrivées redeviennent régulières. À 15 i/s, la cible varie de 67 à 400 ms. La régie indique la cible en images et l’attente mesurée en millisecondes. Pour garder plusieurs projecteurs calés entre eux, choisir la même réserve fixe de 1, 2 ou 4 images et activer **Horloge OMT** sur les stations synchronisées. Le mode adaptatif utilise l’horloge locale de chaque sortie.

Ces durées correspondent à la réserve visée à la cadence de la source. À zéro, la dernière image prête est proposée au prochain passage du moteur de rendu. La régie affiche sous **File** l’attente médiane mesurée entre la mise en file de l’image décodée et sa demande de rendu, avec le 95ᵉ centile en infobulle. Le calcul porte sur les 180 dernières demandes au maximum. Il exclut les images remplacées avant soumission et le temps de balayage de l’écran.

En OMT comme en NDI, chaque récepteur utilise par défaut son horloge locale et régularise les petites fluctuations d’arrivée. Une interruption ou un changement de cadence recale la file. Le mode **Synchronisé** sélectionne deux images de réserve. Pour partager une échéance entre stations, activer en plus **Horloge OMT** sur des sources Arborescence et des machines à l’heure. Voir les [conditions de calage](PI.md). L’ancienne option de suivi de l’horloge est reprise en mode Sécurisé.

## Station RECEIVE et SEND

[Installer et utiliser la station Raspberry Pi et la régie Mac](PI.md). Deux réceptions indépendantes en fenêtre ou en plein écran et une émission de caméra USB ou CSI. Chaque voie propose OMT ou NDI. La bibliothèque NDI est facultative et fournie séparément. La passerelle Syphon émet en OMT. Les sorties graphiques Qt et le banc de mesure KMS s’utilisent séparément.

## Station Windows x64

[Guide du prototype Windows](windows/LISEZ-MOI.txt). Depuis le Mac, la commande `bash windows/build.sh` compile le lanceur et le codec Intel, puis assemble `build/Arborescence-Windows-x64.zip`. Depuis la version 0.3.2, la régie propose le choix du système dans la fiche de la station. Le lecteur Windows utilise Direct3D 11 pour les flux compatibles en 1920 × 1080 et 3840 × 2160, Qt en secours et DirectShow pour la caméra. Sur la webcam **HD Camera** en MJPEG 1080p30 ou 2160p15, le décodage Intel Quick Sync est essayé automatiquement. Le statut de SEND indique le moteur retenu. Voir les [mesures 4K15 en boucle locale](ESSAIS.md#quick-sync-et-direct3d-11-en-4k15). Le calage DMA-BUF et les réglages système du Pi restent propres à Linux. Les [essais sur Celeron N5095](ESSAIS.md#station-windows-x64-et-webcam-usb) couvrent deux réceptions en fenêtre et un retour caméra simultané. Deux sorties physiques restent à tester sur ce PC.

Pour contrôler la caméra sur un autre poste, suivre le [test de réception 4K15 sur Mac en NDI et OMT](ESSAIS.md#réception-4k15-sur-mac-depuis-la-webcam-usb-windows).

## Essai sur Mac sans réseau externe

Utiliser un Mac Apple Silicon, Xcode, Git et Python 3.10 ou plus récent. La première compilation récupère les sources de Syphon et de libvmx aux révisions fixées dans le script.

```sh
bash build.sh
python3 -m unittest discover -s tests
python3 tests/loop.py --syphon --detail --count 2 --seconds 30
```

Deux serveurs Syphon privés produisent des mires animées. Deux clients Metal récupèrent les textures, le codec VMX les compresse et deux connexions OMT sur 127.0.0.1 les acheminent au récepteur. Les compteurs du bandeau inférieur sont relus dans les images décodées. À 30 secondes, viser 1 800 paires, aucun maintien et aucune erreur de numéro. Le test se termine seul. Il n’ouvre aucune fenêtre de projection.

## Régie

```sh
python3 bridge.py --list
python3 regie.py start duo.json
```

Dans un autre terminal, lancer le récepteur, puis envoyer si nécessaire des commandes de régie. Une seule connexion vidéo est admise par voie. Les commandes ci-dessous coupent la première image au noir, puis remettent la mire.

```sh
python3 receiver.py 127.0.0.1 1 2 --seconds 60
python3 regie.py mode 1 0
python3 regie.py mode 1 2
```

Une session JSON de version 1 associe de une à huit sorties à des entrées. Copier `duo.json` dans un fichier personnel `show.local.json`. Chaque objet contient `channel` et une seule des propriétés suivantes.

| Entrée | Valeur | Usage |
| --- | --- | --- |
| `source` | libellé complet imprimé par `--list` | Flux Syphon local. La casse et le nom du serveur comptent. |
| `movie` | chemin local d’un fichier SDR | Lecture vidéo en boucle sur le Mac, sans audio. Cadence adaptée au profil, cadrage conservé avec bandes noires. |
| `pattern` | `bars` ou `detail` | Mire générée, barre mobile et compteur par image. |

Le mode fichier utilise FFmpeg. Pour une copie isolée sur Mac Apple Silicon, exécuter `python3 -m pip install --target build/tools --no-deps --only-binary=:all: imageio-ffmpeg==0.6.0`. La passerelle privilégie cette copie, puis la commande ffmpeg du PATH. La lecture commence au premier abonnement et se met en attente lors du passage en mire ou au noir. Les fichiers de plusieurs voies démarrent indépendamment. La lecture autonome sur Pi sans Mac reste à développer.

Les propriétés facultatives `height` et `fps` définissent le profil de chaque sortie. Les hauteurs 480, 720 et 1080 acceptent 24, 25, 30, 50 ou 60 i/s. Le 2160p accepte 24, 25 ou 30 i/s. Régler le banc de réception sur les mêmes valeurs.

Pour le direct, régler chaque application source sur le profil choisi, par défaut 1080p30 SDR, fond opaque et une sortie Syphon distincte par voie. Sillage, MadMapper, Resolume Arena, Millumin et TouchDesigner sont des sources candidates sur Mac. Le contrôle individuel des versions et de leurs sorties reste à faire. Arborescence se compile et fonctionne indépendamment de ces applications. La passerelle lit la dernière texture BGRA8 disponible, répète l’image si nécessaire et passe au noir après 500 ms sans nouvelle texture. Un changement de format ou la perte du client peut arrêter la voie. Relancer la voie après correction. La mire intégrée sert au diagnostic, la création générative artistique peut arriver via Syphon.

**OSC** utilise UDP sur 127.0.0.1, port 6600 + numéro de voie. Le message `/arborescence/1/mode` attend un entier 32 bits. 0 donne le noir, 1 rappelle la source ou le fichier configuré, 2 affiche la mire. La commande 1 est ignorée sur une voie sans source. Le superviseur centralise le lancement et les compteurs des émetteurs. Ctrl-C arrête le superviseur. Sur le Mac, Arborescence.app pilote plusieurs stations par SSH dans une même fenêtre. Chaque lecteur du Pi reste actif si la régie se ferme.

## Essai Ethernet

Sur un réseau de test isolé, remplacer les adresses d’exemple. La première est celle de l’interface Ethernet du Mac. L’option `--lan` ouvre explicitement le flux vidéo et annonce son nom par Bonjour. Vérifier l’interface utilisée si le Mac possède plusieurs connexions. Les flux ne sont ni chiffrés ni authentifiés. Aucune découverte en mode local.

```sh
# Mac, voies 1 et 2, TCP 6501 et 6502
python3 regie.py start duo.json --lan 192.0.2.10
```

Sur le Pi, utiliser Raspberry Pi OS 64 bits, Git, G++, Clang, Python 3 et, pour l’affichage direct, pkg-config et libdrm-dev. Depuis une copie du dépôt sur le Pi, commencer sans écran.

```sh
bash pi/diagnostic.sh
bash build.sh
python3 receiver.py 192.0.2.10 1 --check --seconds 60
python3 receiver.py 192.0.2.10 1 2 --check --seconds 60
```

L’option `--check` est réservée à la mire. Avant le test, synchroniser les horloges du Mac et du Pi sur une même référence et vérifier leur écart. Lire [le protocole HDMI](ESSAIS.md) avant d’activer `--kms`.

### Deux parcours de réception

- **OMT Player de référence** sur Pi 5, à essayer sur Pi 4. Utiliser le [guide amont](https://github.com/openmediatransport/omtplayer/tree/38d2947e051ee5f38282b65f95836cb1e9a6d127), .NET 10, démarrage en console et HDMI 0. Dans le navigateur de régie, ouvrir `http://ADRESSE_DU_PI:8080/` et choisir la source `NOMDUMAC (Arborescence 01)`. Vérifier le format reçu et celui retenu dans le journal. Ce parcours utilise le lecteur standard, avec sa propre gestion du temps.
- **Récepteur expérimental Arborescence** pour les mesures et la double sortie. Il s’abonne directement aux ports fixes de la passerelle, sans installation .NET. Il attend les horodatages et le profil précis de cette passerelle. Fermer OMT Player avant de reprendre une même voie ou le contrôleur HDMI.

## Sources et licences

Code du projet sous [licence MIT](LICENSE). Dépendances externes compilées séparément, [Syphon Metal](https://github.com/Syphon/Syphon-Framework/tree/f4761677a45b8034a3c2069ec0f3d2553da81fba) et [libvmx](https://github.com/openmediatransport/libvmx/tree/31724bb96530325a989bc157c8e07538d6f1c4db). Conserver leurs notices et celles des composants embarqués pour une redistribution binaire. Les binaires et les médias personnels sont exclus du dépôt.

La passerelle implémente le sous-ensemble vidéo du [protocole OMT 1.0](https://github.com/openmediatransport/libomtnet/blob/5395139d45cf47bf9f90364bf68f9960183e7638/PROTOCOL.md), TCP, abonnement vidéo, VMX1 SQ, sans audio, alpha, tally ni aperçu basse définition. Pour contrôler le décodage avec le [SDK officiel](https://github.com/openmediatransport/libomtnet/releases/tag/v1.0.0.19), lancer `bash tests/interop.sh /chemin/vers/Libraries/MacOS` sur Mac.
