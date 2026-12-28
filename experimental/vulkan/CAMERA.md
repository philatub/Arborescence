# Caméra et réception Vulkan · 28 décembre 2026

## Choisir un traitement dans la régie

Dans SEND, sélectionner la caméra, le format et la cadence. Le menu **Traitement caméra** apparaît si la station annonce le module. Régie Mac et les télécommandes iOS et iPadOS envoient la même commande. Le bouton de capture reste indépendant du moteur de réception.

| Traitement | Entrée | Flux transmis |
| --- | --- | --- |
| Direct, par défaut | Formats du pilote | Définition de capture et cadence conservées |
| Vulkan · miroir horizontal | 1080p ou 2160p, 4:2:0 | Même définition et cadence, inversion gauche-droite |
| Vulkan · UHD vers 1080p | 2160p, 4:2:0 | Moyenne de blocs 2 × 2 sur chaque plan, cadence conservée |

Choisir Direct lorsqu’aucune transformation n’est nécessaire. En particulier, une réduction UHD 15 i/s donne du 1080p15. Pour obtenir du 1080p30, choisir la capture à 30 i/s. Les choix Vulkan sont facultatifs. Une demande incompatible échoue explicitement pour éviter tout changement silencieux de format ou d’orientation.

### Chemin de l’image

- Le Pi 4 livre des images I420 de l’IMX477 via Picamera2. Sur le PC Intel, la webcam USB HD Camera livre du MJPEG. Les essais ont confirmé le décodage Quick Sync de cette source en UHD et HD. Le lecteur du tube FFmpeg peut écrire directement dans les tampons d’entrée Vulkan de la station Windows.
- Le shader traite séparément la luminance et les deux plans de chrominance. Le miroir UHD traite seize échantillons par invocation. Le mode de réduction applique une moyenne entière arrondie sur quatre échantillons. Le code de contrôle compare chaque octet aux résultats d’un calcul CPU indépendant. Les trois transformations concordent sur les deux GPU, dans les deux tampons.
- Le GPU prépare l’image suivante pendant que le processeur ou le SDK utilise la précédente. Chaque tampon reste réservé jusqu’au retour de l’encodeur. La voie caméra conserve les numéros de séquence CSI associés à chaque image. La production s’arrête avant la libération de la mémoire GPU.
- Le traitement de la caméra se situe avant la compression. VMX reste chargé de l’encodage OMT et le SDK NDI de celui du NDI. Quick Sync intervient au décodage du MJPEG. La régie indique le temps de préparation moyen, transferts et attente GPU compris.
- Une copie vers deux tampons CPU en alternance est réservée au miroir CSI UHD en NDI. Le dernier relevé de l’appel NDI sur le Pi est passé de 74,44 ms sans copie à 47,76 ms avec copie lors des essais individuels. Le compteur CSI a signalé trois images perdues en incluant la mise en régime, sur 303 images traitées au dernier relevé. Ce sont deux fenêtres de mesure distinctes. Les résultats du contrôle individuel figurent ci-dessous.

## Mesures caméra vers Mac

Le Mac décode les flux principaux sur le réseau local sans conserver les images. Les essais emploient du SDR 4:2:0, OMT SQ avec le nombre automatique de threads ou le profil de compression du SDK NDI. La cadence est le nombre d’intervalles entre images décodées divisé par le temps entre la première et la dernière. Le banc ignore les trois premières secondes. Des arrivées groupées peuvent momentanément dépasser la cadence nominale. L’intervalle maximal renseigne sur les à-coups, sans mesurer la latence de bout en bout.

| Capture → émission | Protocole | Fenêtre | Pi 4, i/s | PC Intel, i/s | P95 Pi / PC (ms) | Max. Pi / PC (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| UHD15 direct | OMT | 8 s | 14,989 | 14,731 | 77,83 / 104,08 | 120,84 / 351,97 |
| UHD15 direct | NDI | 8 s | 15,112 | 15,017 | 93,86 / 97,31 | 157,51 / 170,77 |
| 1080p30 miroir | OMT | 7 s | 30,014 | 29,994 | 40,88 / 54,8 | 49,2 / 93,86 |
| 1080p30 miroir | NDI | 7 s | 29,976 | 30,071 | 38,29 / 56,78 | 50,9 / 102,83 |
| UHD15 → 1080p15 | OMT | 9 s | 14,99 | 14,94 | 79,51 / 101,43 | 99,3 / 370,24 |
| UHD15 → 1080p15 | NDI | 9 s | 15,009 | 15,046 | 95,4 / 98,79 | 126,38 / 124,33 |
| UHD15 miroir | OMT | 10 s | 15,004 | 15,004 | 82,13 / 88,03 | 163,42 / 387,56 |
| UHD15 miroir | NDI | 18 s | 14,972 | 14,98 | 78,94 / 88,4 | 95,04 / 159,36 |

Ces résultats proviennent de plusieurs étapes du développement. Le [relevé complet](camera.tsv) indique la fenêtre réelle et le nombre d’images décodées. La colonne des écarts PTS compte les sauts d’horodatage dépassant une période et demie. Ces écarts ne comptabilisent pas directement les pertes réseau.

- `direct` et `directpc` servent de référence sans traitement. `gpu` correspond au premier shader séquentiel. Sur le Pi, le miroir UHD a donné 7,742 i/s en OMT et 6,625 i/s en NDI.
- `fast` et `hd30` utilisent le calcul par lignes et le traitement parallèle. Les essais de réduction et de miroir HD précèdent l’optimisation spécifique du miroir UHD.
- `vec` regroupe le traitement UHD par blocs de seize échantillons. `cached` ajoute une copie CPU, à ce stade défavorable à la cadence. `final` réduit la taille de la grille de calcul et utilise encore la sortie GPU directement.
- Les fenêtres NDI de `vectorcache` sur Pi et de `final` sur PC se chevauchent. Le Mac a reçu 15,01 i/s du Pi et 14,321 i/s du PC avec des intervalles maximaux respectifs de 496,64 et 451,66 ms. Une moyenne proche de 15 i/s ne garantit donc pas un mouvement régulier. La série `confirm` mesure ensuite chaque station séparément avec la copie CPU réservée au Pi pour ce profil.
- La carte d’acquisition USB du PC est restée inactive. Les flux de test se limitent au réseau local. Les règles du pare-feu, les paramètres réseau du système et les installations stables sont inchangés.

## Réception sur les deux postes

Avec une réserve de zéro ou une image, le décodeur OMT peut écrire dans une zone mémoire partagée avec Vulkan. Le SDK NDI impose de libérer rapidement la trame reçue. Le client copie cette trame directement dans la zone partagée. Une clôture Vulkan conditionne la réutilisation de chaque tampon. Les réserves plus longues conservent le chemin de copie classique. La variable `ARBO_VK_STAGING=1` force ce dernier pour comparaison.

Même mire émise par le Mac vers les deux clients. Une voie par station, réserve d’une image, sept secondes après la mise en régime, sortie 1080p. Le poste Windows utilise son écran 60 Hz. Le Pi utilise uniquement sa sortie virtuelle Wayland. Même configuration NDI que pour le [premier essai plein écran](AFFICHAGE.md). Les décomptes correspondent aux soumissions acceptées par Vulkan.

| Mire reçue | Pi, images | Pi, i/s | PC, images | PC, i/s |
| --- | ---: | ---: | ---: | ---: |
| OMT 1080p60 | 416 | 59,43 | 417 | 59,57 |
| OMT 2160p15 | 104 | 14,86 | 105 | 15,0 |
| NDI 1080p60 | 417 | 59,54 | 417 | 59,57 |
| NDI 2160p15 | 104 | 14,86 | 105 | 15,0 |

Toutes les images soumises pendant ces fenêtres ont utilisé les tampons partagés. Les compteurs internes ne signalent aucun rejet. Ces données ne permettent pas de conclure à l’absence de pertes en amont ni de valider la synchronisation physique des deux sorties du Pi.

## Reproduire les essais

Suivre les instructions de compilation du [banc Vulkan](README.md) et utiliser des copies de test selon le [guide des archives](AFFICHAGE.md). Le script de vérification ne sollicite aucune caméra. Le script de capture exige un périphérique explicite et émet sur le réseau local uniquement pendant le test. Exécuter un seul émetteur de test par station et vérifier que la voie SEND est libre.

```sh
python3 experimental/vulkan/verify_camera.py
python3 experimental/vulkan/camera_test.py OMT --camera csi:0 --format YUV420 --ip "$PI_IP" --name ArboEssai --mode mirror --height 2160 --seconds 45
```

Sous Windows, utiliser le Python de la station et l’identifiant DirectShow exact de la webcam avec le format `mjpeg`. Pour NDI, remplacer OMT par NDI et sélectionner le nom complet annoncé. Sur le Mac, lancer la mesure pendant la diffusion.

```sh
python3 tests/ndi_receive.py --protocol omt "$PI_IP:6510" --seconds 18
python3 tests/ndi_receive.py --protocol ndi "$NDI_NAME" --seconds 18
```

Le test s’arrête après le départ des lecteurs ou à l’expiration de sa durée maximale. La validation longue durée, la mesure optique de latence et la double sortie HDMI restent à effectuer.
