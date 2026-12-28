# Banc de validation

## Mesuré sur Mac Apple Silicon, macOS 26.6.2

Exécution de `python3 tests/loop.py --syphon --detail --seconds 60`. Deux mires privées numérotées, Syphon Metal, compression VMX1 SQ, TCP en boucle locale, décompression BGRX et contrôle des compteurs en mémoire. La fenêtre mesurée commence après une seconde de mise en régime. La mire détaillée est synthétique. La charge varie avec le contenu.

| Mesure | Voie 1 | Voie 2 |
| --- | ---: | ---: |
| Images décodées en 59,997 s | 3 600 | 3 600 |
| Débit OMT moyen, hors TCP/IP et Ethernet | 208,85 Mbit/s | 207,96 Mbit/s |
| Temps de décodage au 95e centile | 2,336 ms | 2,295 ms |
| Sauts de numéro, codes erronés, files saturées | 0 | 0 |

3 600 paires disponibles à l’échéance, aucun maintien. Retard maximal du réveil logiciel de 8,314 ms. Le temps de décodage inclut le chargement du bloc VMX et la conversion en pixels sur le Mac. La mesure exclut le transfert HDMI, la latence optique et toute liaison Ethernet physique.

Sur le même Mac, le récepteur indépendant libomt v1.0.0.19 a décodé et vérifié 120 images consécutives du banc privé. Le test OSC a contrôlé les pixels après sélection de la mire, passage au noir, retour au fichier et reconnexion. Le fichier objet du module KMS a été compilé pour Linux ARM64 avec les en-têtes libdrm 2.4.114. L’édition de liens a ensuite été vérifiée sur le Pi 4. L’essai en console KMS physique reste à faire. Les essais Wayland avec deux écrans figurent plus bas. Les huit sorties simultanées restent à tester.

## Réception OMT et NDI sur Mac M4

Essai local de 15 s par configuration en 1 920 × 1 080 à 30 i/s. La mire détaillée animée alimente les deux émetteurs. Le récepteur produit du BGRX en mémoire. La colonne CPU mesure le temps processeur du seul processus récepteur divisé par la durée écoulée. La dernière colonne indique le 95ᵉ centile des intervalles entre deux images décodées sur chaque voie. Cet intervalle ne mesure pas la latence de bout en bout.

| Protocole | Voies | Images par voie | Cadence par voie (i/s) | CPU (cœurs) | Intervalle P95 (ms) |
| --- | ---: | --- | --- | ---: | --- |
| OMT | 1 | 450 | 29,99 | 0,162 | 39,20 |
| NDI | 1 | 450 | 29,98 | 0,161 | 38,42 |
| OMT | 2 | 450 et 450 | 29,98 et 29,98 | 0,319 | 36,24 et 37,67 |
| NDI | 2 | 450 et 451 | 29,99 et 30,06 | 0,281 | 37,49 et 37,53 |

Les deux protocoles atteignent la cadence cible sur ce Mac. La fenêtre de mesure dure de 15,00 à 15,01 s et ses bornes peuvent inclure une image supplémentaire. Un seul passage, sans écran ni réseau physique, ne suffit pas à établir un avantage durable ni à prévoir les performances du Pi.

Pour reproduire, exécuter `python3 tests/compare.py local OMT --count 1` puis remplacer OMT par NDI et répéter avec `--count 2`. Les mires NDI sont annoncées sur le réseau. Utiliser un réseau de test. Pour comparer sur un Pi, lancer les commandes suivantes séparément par protocole. Remplacer les adresses d’exemple et relever les limitations électriques et thermiques en parallèle. Le débit `eth0_Mbps` comprend tout le trafic entrant sur cette interface.

```sh
# Mac, puis Pi pendant l’émission OMT
python3 tests/lan.py 192.0.2.10 192.0.2.20 --seconds 60
python3 tests/compare.py measure OMT --host 192.0.2.10 --count 2

# Mac, puis Pi pendant l’émission NDI
python3 tests/compare.py publish NDI --count 2 --seconds 60
python3 tests/compare.py measure NDI --count 2
```

## Contrôles fonctionnels supplémentaires sur le Mac

- La boucle privée Syphon vers OMT en 2160p30 a vérifié 150 images numérotées en 5 s, sans erreur, maintien ni retard. Ce contrôle court en mémoire ne qualifie pas un Pi en UHD.
- `python3 tests/ndi_loop.py` a contrôlé la dominante de couleur sur 20 images I420 puis 20 images BGRX. La source est une mire synthétique.
- Avec PyQt5 hors écran, `python3 tests/mixed.py` a présenté une mire OMT en fenêtre et une mire NDI en plein écran virtuel. Le dernier relevé indiquait 29,9 i/s soumises pour chaque voie. Les deux réceptions se sont arrêtées et le contrôle de cadence a limité le 2160p à 30 i/s. La découverte peut demander une actualisation.
- Les deux essais NDI annoncent une mire temporaire sur le réseau. Ils n’ouvrent aucune caméra.

## Station Windows x64 et webcam USB

Essais du 24 décembre 2026 avec Arborescence 0.3.1, Windows 10 21H1 et Intel Celeron N5095. Le Mac envoie par Ethernet deux mires animées distinctes en 1080p30. Le PC les reçoit dans deux fenêtres Qt de 640 × 360 sur un seul bureau 1280 × 720 à 60 Hz. En parallèle, la station renvoie au Mac la vidéo de la webcam USB « HD Camera » sélectionnée dans DirectShow. La source virtuelle NewTek est restée inutilisée.

Le Mac compte les images décodées pendant 30 s après deux secondes de mise en régime. Le premier format reçu a été vérifié à chaque passage. À 30 i/s, la référence est de 900 images. Les bornes de mesure peuvent déplacer le compte d’une image. Le P95 correspond au 95ᵉ centile des intervalles entre deux décodages successifs du retour. Il ne mesure ni la latence de bout en bout ni l’écart entre les deux sorties. Le comptage ne vérifie pas l’unicité des vues du capteur.

| Entrées du PC | Retour USB vers le Mac | Images sur Mac | Cadence (i/s) | Intervalle P95 (ms) | CPU global du PC, relevés ponctuels |
| --- | --- | ---: | ---: | ---: | ---: |
| 2 OMT | OMT 1080p30 | 801 | 26,70 | 84,65 | 91 à 97 % |
| 2 OMT | OMT 720p30 | 899 | 29,97 | 61,88 | 70 %, puis 86 % pendant la recherche des sources |
| 2 NDI | NDI 1080p30 | 899 | 29,97 | 65,79 | 98 % |
| 2 NDI | NDI 720p30 | 900 | 30,00 | 58,30 | 85 % |
| 2 NDI | OMT 1080p30 | 898 | 29,93 | 66,89 | 97 % |
| 2 NDI | OMT 720p30 | 899 | 29,97 | 52,59 | 79 % |

Sans retour caméra, les compteurs d’images soumises à Qt indiquaient environ 29,9 à 30,0 i/s par voie en OMT et 29,5 à 30,0 en NDI. La charge globale relevée atteignait respectivement 52 à 59 % et 60 à 70 %, TeamViewer compris. Avec le retour NDI 1080p30, une voie est descendue ponctuellement à 28 i/s avec remplacement d’image. Certaines fenêtres étaient masquées par la station. Le nombre d’images effectivement présentées, le déchirement, la rémanence et la synchronisation de deux sorties restent à mesurer sur deux écrans.

Pour garder de la marge sur ce PC, commencer avec deux entrées OMT 1080p30 et un retour OMT 720p30. Pour un retour 1080p30, les deux configurations avec entrées NDI approchent 30 i/s mais la charge atteint 97 à 98 %. Chaque combinaison a fait l’objet d’un seul passage court.

Sur le Pi 4, le retour OMT 1080p30 atteignait 30,00 i/s avec deux entrées OMT et 21,37 i/s avec deux entrées NDI lors de la série optimisée de 30 s. Avec deux entrées NDI et le retour OMT 720p30, il atteignait 30,00 i/s. Les essais du Pi utilisent une caméra CSI et deux sorties HDMI 1080p60 en plein écran. Ces différences empêchent d’attribuer les écarts au seul processeur ou au seul protocole.

### Reproduire le comptage du retour Windows

Lancer les deux mires depuis le Mac comme pour le banc du Pi, puis régler les deux voies RECEIVE en fenêtre et activer SEND sur la webcam USB. Sur le Mac, exécuter la commande du protocole choisi avec les adresses de la station et du Mac ou le nom NDI exact. Remplacer les exemples et adapter `--height` à 720 ou 1080. Arrêter SEND et les deux réceptions à la fin de la série.

```sh
python3 tests/camera_return.py receive 192.0.2.20 192.0.2.10 --port 6510 --height 720 --seconds 30
python3 tests/camera_return.py receive --ndi-source 'STATION (Caméra PC)' --height 1080 --seconds 30
```

Le compteur reprend la méthode de la sonde utilisée pendant les essais Windows et vérifie désormais le profil de chaque image. Utiliser `p95_exclusive_ms` pour comparer au tableau Windows. Le champ historique `p95_ms` conserve le calcul inclusif. Aucun fichier image n’est créé.

## Pi 4 en Ethernet Gigabit avec deux écrans 1080p60

Le Mac M4 et le Pi 4 sont reliés en Ethernet à 1 Gbit/s duplex intégral. Les deux écrans annoncent 720p60 comme mode préféré et acceptent le 1080p60. Le bureau Wayland est étendu sur HDMI-A-1 et HDMI-A-2 en 1 920 × 1 080 à 60 Hz. Les mires détaillées et le retour caméra demandent chacun 1 920 × 1 080 à 30 i/s. Chaque relevé dure 30 s après la mise en régime.

### Du décodage à la présentation

Sans affichage, les deux flux OMT donnent 29,97 et 29,97 i/s à 217,21 Mbit/s au total. NDI donne 29,73 et 29,77 i/s à 233,25 Mbit/s. En plein écran, la première version Qt effectue des copies et des dessins intermédiaires. Le banc `tests/hdmi30.py` y compte 9,60 et 9,57 images distinctes dessinées par seconde en OMT, puis 4,50 et 4,50 en NDI.

Sur le chemin accéléré, `tests/direct30.py --app` utilise les voies réelles du lecteur. Le test lit les numéros des mires dans les tampons et les associe aux retours de présentation de Wayland. Les lignes ci-dessous concernent cette seconde méthode. La cadence optique, le tearing et la rémanence doivent encore être contrôlés en filmant les deux écrans ensemble.

| Entrées du Pi | Retour caméra vers le Mac | Images distinctes HDMI 1 / HDMI 2 | Numéros communs | Écart P95 | Caméra reçue |
| --- | --- | ---: | ---: | ---: | ---: |
| 2 OMT | Aucun | 900 / 900 | 899 | 11,83 ms | — |
| 2 NDI | Aucun | 900 / 900 | 899 | 11,84 ms | — |
| 2 OMT | CSI en OMT | 900 / 900 | 900 | 11,84 ms | 900 images, 30,00 i/s |
| 2 NDI | CSI en OMT | 899 / 901 | 899 | 38,18 ms | 581 images, 19,37 i/s |

L’écart P95 est le 95ᵉ centile de la différence absolue entre les horodatages de présentation d’un même numéro. Les deux sorties ont leur propre phase de balayage. Les bornes de la fenêtre peuvent décaler d’une image les ensembles de numéros. Dans la dernière ligne, un saut a été détecté sur la première voie. Cette ligne correspond au premier réglage de réception NDI en UYVY, avant le passage au mode de décodage natif du SDK.

La caméra réelle est restée en OMT pour les comparaisons ci-dessus, avec un seul destinataire et sans annonce. Le Mac a compté ses images décodées sur la même fenêtre à partir de l’écart d’horloge estimé. Aucun fichier d’images de caméra n’est produit.

### Retour H.264 matériel

Un essai distinct a vérifié l’utilisation de `/dev/video11`, encodeur bcm2835-codec du Pi 4, par `rpicam-vid`. Profil High demandé, niveau 4.1 demandé, débit cible 12 Mbit/s, GOP de 30 images. Le Mac a décodé le flux élémentaire H.264 transporté via SSH à 29,82 i/s sur un essai court sans projection. La détection automatique de la cadence par FFmpeg sur ce flux brut a indiqué 25 i/s. La cadence mesurée provient des heures de sortie des images, sans conversion de cadence.

Le premier essai simultané de ce retour avec deux réceptions NDI a été interrompu par des erreurs d’entrée/sortie sur le SSD système. Le système est passé en lecture seule. Cet essai est exclu des résultats de performance. La simultanéité de l’incident et de la capture ne démontre pas de lien de causalité.

### Reprise après redémarrage du Pi 4

Le Kingston a redémarré en USB 3 à 5 Gbit/s via le pont ASMedia en mode UAS. Le volume système est revenu en lecture-écriture. Le journal du noyau était volatil et la trace du démarrage précédent a disparu. Le message du chargeur d’amorçage signalait un délai dépassé sur le stockage USB. On ne peut attribuer la panne à la webcam, à l’alimentation ou au SSD à partir de ces éléments. Pour la reprise, les relevés de test du Pi ont été dirigés vers la mémoire vive et le Mac. La caméra utilisée est l’IMX477 sur nappe. Les webcams restent à essayer séparément.

En réception seule avant cet incident, les deux voies OMT consommaient ensemble 1,421 cœur et 217,67 Mbit/s sur eth0. Les deux voies NDI consommaient 2,261 cœurs et 235,53 Mbit/s. La charge en cœurs concerne le processus de réception et de présentation. Le débit inclut tout le trafic entrant.

Les essais suivants utilisent deux mires 1080p30 distinctes sur deux HDMI 1080p60. La fenêtre commune dure 30 s. L’avance estimée de l’horloge du Pi sur celle du Mac était de 67 à 68 ms. La colonne « Sauts » compte les numéros manquants à l’intérieur de chaque séquence.

| Entrées du Pi | Retour CSI vers le Mac | Images HDMI 1 / 2 | Sauts 1 / 2 | Paires | Écart P95 | Images décodées sur Mac |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2 OMT | H.264 High 1080p30 | 900 / 900 | 0 / 0 | 900 | 15,17 ms | 900 à 30,00 i/s |
| 2 NDI | H.264 High 1080p30 | 781 / 804 | 121 / 98 | 699 | 134,87 ms | 870 à 29,00 i/s |
| 2 NDI | H.264 Baseline 1080p30 | 889 / 887 | 8 / 12 | 875 | 198,46 ms | 902 à 30,07 i/s |
| 2 NDI | OMT 1080p30 | 900 / 900 | 0 / 1 | 899 | 31,81 ms | 641 à 21,37 i/s |
| 2 NDI | OMT 720p30 | 900 / 899 | 0 / 0 | 899 | 31,78 ms | 900 à 30,00 i/s |

Les essais H.264 passent par SSH et le décodeur FFmpeg du Mac. Ils sont distincts des modes SEND de la station. Le passage à Baseline s’accompagne d’un mode capteur 8 bits et de la désactivation du débruitage. Les écarts ne peuvent donc pas être attribués au seul profil. Les 902 images mesurent les arrivées décodées dans la fenêtre, sans vérification de leur unicité. La cadence optique de la caméra n’a pas été mesurée.

Pour privilégier deux projections et un retour en 1080p30, retenir OMT sur les trois voies pour les prochains essais. Avec deux entrées NDI, le retour OMT 720p30 a maintenu la cadence de la caméra avec un écart de présentation encore supérieur à une période de balayage au 95ᵉ centile.

### Synchronisation des deux sorties OMT

Trois passages de 60 s sur le même démarrage avec deux entrées OMT et le retour caméra OMT en 1080p30. Les écrans conservent leur mode 60 Hz. Le calcul du décalage compare les horodatages du compositeur pour les seuls numéros présents sur les deux sorties. Le Mac mesure les arrivées du retour décodé sur la fenêtre commune, avec une correction d’horloge estimée entre 67 et 70 ms. Une arrivée près de la borne peut changer le décompte d’une image.

| Réglage | HDMI 1 / 2 | Paires | Médiane | P95 | Maximum | Au-delà de 16,67 ms | Caméra sur Mac |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Sans correction relative | 1 800 / 1 800 | 1 800 | 15,13 ms | 15,16 ms | 18,21 ms | 4 | 1 775 |
| Première correction | 1 800 / 1 800 | 1 799 | 1,54 ms | 15,13 ms | 18,23 ms | 67 | 1 800 |
| Correction affinée | 1 800 / 1 800 | 1 800 | 1,54 ms | 1,55 ms | 18,23 ms | 32 | 1 800 |

Chaque sortie a présenté 1 800 images distinctes sans saut de numéro lors des trois passages. La correction affinée réduit le décalage habituel, mais les écarts supérieurs à un rafraîchissement restent plus nombreux que lors du passage sans correction. Les intervalles entre deux images successives sur une sortie ont atteint 50,02 ms avec le réglage affiné. La dernière correction appliquée était de 6 ms sur HDMI-A-1 et de 0 ms sur HDMI-A-2. Ces valeurs sont calculées pendant l’essai et peuvent varier après redémarrage.

Le passage de confirmation de 120 s avec la correction affinée donne **3 600 images distinctes par sortie, 3 600 paires, aucun saut ni erreur de numéro**. L’écart médian est de 1,54 ms, le P95 de 1,55 ms et le maximum de 18,22 ms. Sur ces paires, 55 dépassent 16,67 ms, soit 1,53 %. Sur la même fenêtre, le Mac a décodé 3 601 images caméra, soit 30,01 i/s. La charge globale du Pi est de 76,8 % en moyenne sur 118 relevés d’une seconde au cœur de l’essai. La température maximale relevée sur cet intervalle est de 59,9 °C. Aucun indicateur de sous-tension ou de limitation et aucune nouvelle erreur sur le stockage pendant cette série. Un avertissement du pilote d’affichage VC4 lors du démarrage a été relevé avant les essais et ne s’est pas répété.

Les mesures portent sur les présentations du compositeur. Une prise de vues rapide et simultanée des deux écrans reste nécessaire pour contrôler le déchirement de l’image, la rémanence et le décalage visible. Deux minutes ne qualifient pas une exploitation de plusieurs heures.

### Refaire le contrôle sur deux écrans

Utiliser le bureau Wayland du Pi, désactiver la mise en veille le temps de l’essai si nécessaire et fermer les autres lecteurs de test. Les commandes suivantes emploient des adresses d’exemple à remplacer. La mire est visible sur les deux sorties. Le retour privé OMT est limité à l’adresse du Mac. Lancer les commandes sur des terminaux séparés, dans l’ordre indiqué. Les outils de mesure n’enregistrent aucune image.

```sh
# Mac, deux mires OMT privées
python3 tests/lan.py 192.0.2.10 192.0.2.20 --seconds 120

# Pi, retour caméra facultatif
python3 tests/camera_return.py send 192.0.2.20 192.0.2.10 --device csi:0 --seconds 110

# Mac, réception du retour facultatif
python3 tests/camera_return.py receive 192.0.2.20 192.0.2.10 --seconds 95 --times /tmp/arbo-times.json

# Pi, depuis le bureau
QT_QPA_PLATFORM=wayland python3 tests/direct30.py OMT --host 192.0.2.10 --seconds 60 --app
```

Pour la comparaison sans correction, ajouter `ARBO_NO_PHASE=1` devant la dernière commande. Pour NDI, substituer à la première commande `python3 tests/compare.py publish NDI --count 2 --seconds 120` et remplacer OMT par NDI dans la dernière. Ces mires NDI sont annoncées sur le réseau. Pour limiter le retour OMT à 720p, ajouter `--height 720` aux deux commandes de caméra. La réception peut s’arrêter à la fermeture de l’émetteur.

Pour compter les arrivées du Mac sur la fenêtre commune, soustraire l’avance mesurée du Pi en secondes au champ `wall` du résultat HDMI. Compter dans le fichier JSON les horodatages à partir de cette borne incluse jusqu’à cette borne augmentée de `seconds`, fin exclue. S’assurer que les arrivées couvrent les deux bornes. Le débit de la caméra en dehors de cette fenêtre peut être différent.

## Raspberry Pi 4 sous Trixie 64 bits, première série en Wi-Fi

Essais du 24 décembre 2026 sur un Pi 4 B rév. 1.1, 4 Go, SSD USB, système arm64 et noyau aarch64. Le Pi est relié au réseau en Ethernet Gigabit. Le Mac M4 émet en Wi-Fi. Les mesures portent sur la vidéo progressive en mémoire avant affichage. Les deux connecteurs HDMI étaient débranchés.

### Même mire détaillée en 1080p30

Chaque configuration est mesurée séparément pendant 15 s, après la mise en régime, avec `tests/compare.py`. Le débit inclut tout le trafic entrant sur eth0. La consommation CPU en cœurs concerne le processus de réception, toutes voies confondues.

| Protocole | Voies | Images reçues par voie | Cadence par voie (i/s) | CPU (cœurs) | Débit total (Mbit/s) | Intervalle P95 (ms) |
| --- | ---: | --- | --- | ---: | ---: | --- |
| OMT | 1 | 450 | 30,00 | 0,879 | 109,91 | 42,18 |
| NDI 6.4 | 1 | 451 | 30,07 | 1,338 | 117,71 | 41,06 |
| OMT | 2 | 381 et 377 | 25,40 et 25,13 | 1,595 | 183,61 | 55,48 et 53,68 |
| NDI 6.4 | 2 | 314 et 379 | 20,93 et 25,26 | 2,149 | 186,50 | 108,05 et 75,61 |

Pour une voie, OMT laisse davantage de temps processeur disponible. Pour deux voies, aucun protocole ne tient la cadence demandée sur cette liaison. Les débits proches et les sauts de numéros côté émetteur OMT invitent à refaire l’essai sur une liaison entièrement filaire. Un seul passage ne permet pas d’attribuer tous les retards au Wi-Fi.

Sur deux mires de barres mobiles en 1080p30, l’option `--bars` à l’émission réduit le débit. Les deux protocoles ont décodé 900 images par voie en 30 s. OMT a utilisé 1,289 cœur et 15,23 Mbit/s au total. NDI a utilisé 1,465 cœur et 7,60 Mbit/s. Une scène de spectacle détaillée peut demander beaucoup plus de débit. Les images NDI sont comptées au décodage sans contrôle du numéro de chaque image.

### Vérification des échéances et des numéros OMT

Le banc `receiver.py --check` vérifie les pixels de chaque compteur. Il attend quatre images, soit 133 ms à 30 i/s. Les résultats proviennent d’essais distincts du tableau précédent. Une image décodée après l’échéance ne peut plus servir à présenter la paire attendue.

| Profil et contenu | Durée | Groupes disponibles à temps | Groupes manquants |
| --- | ---: | ---: | ---: |
| 1 × 1080p30, détail | 15 s | 442 / 450 | 8 |
| 2 × 1080p30, détail | 15 s | 0 / 450 | 450 |
| 2 × 1080p30, barres mobiles | 30 s | 900 / 900 | 0 |
| 2 × 720p30, détail | 30 s | 900 / 900 | 0 |

Les deux séquences réussies ne présentent ni saut de compteur ni erreur de pixels dans le code des mires. Pour les deux voies 1080p30 détaillées, les 365 et 386 images décodées étaient toutes en retard. Le décalage d’horloge estimé via SSH est passé de 70 à 15 ms entre deux relevés. Vérifier la référence temporelle avant un essai optique.

### Décodage et caméra

`python3 tests/pi_pair.py --seconds 30` rejoue en RAM deux boucles de 60 images VMX détaillées préencodées, avec deux fils de décodage par voie. Les 900 paires ont été décodées et leurs compteurs vérifiés dans la période de 33,33 ms. Le 95ᵉ centile vaut 23,65 ms, le maximum 31,62 ms. Cette mesure exclut le transport, le transfert au bureau graphique et la projection.

La caméra CSI IMX477 a fourni 151 images sans erreur en boucle locale OMT en 1080p30. Le débit mesuré entre les première et dernière images atteint 30,03 i/s. Le test NDI local a contrôlé deux aplats de 20 images en I420 puis en BGRX. La caméra réelle n’a pas été diffusée sur le réseau.

Le relevé le plus chaud des journaux de mesures réseau est de 47,7 °C. Le dernier contrôle du micrologiciel indique `throttled=0x0`. Aucun épisode de sous-tension ni de bridage n’a été signalé pendant les essais de ce démarrage. Les modules VMX et KMS ont été compilés et liés pour ARM64. La régie voit la caméra, le composant NDI et zéro écran physique. La sortie virtuelle NOOP du bureau est écartée. Aucun test de rémanence ou de déchirure sur écran n’a encore été réalisé.

## Première série sur Pi 4, système 32 bits

Pi 4 de 4 Go sous Bullseye armhf, noyau 64 bits. Mac en Wi-Fi et Pi relié en Ethernet Gigabit. Mire OMT détaillée en 1080p30 pendant 15 s. Avec quatre fils de décodage, une voie a fourni 447 images, soit 29,8 i/s à 103,31 Mbit/s utiles. Avec deux fils par voie, les deux flux ont fourni 219 et 220 images, soit environ 14,6 i/s chacun. Dans les deux essais, aucune des 450 échéances de présentation n’a été tenue. Contrôler l’écart des horloges et le délai réseau en Ethernet avant d’interpréter les retards.

La caméra CSI IMX477 a fourni 151 images décodées en boucle locale OMT à 16,65 i/s, encodage et décodage simultanés sur le Pi. Ce chiffre ne caractérise pas l’émission seule. Un épisode de sous-tension a été enregistré avant le redémarrage. Après mise à jour et redémarrage, le dernier contrôle indiquait 51,1 °C et `throttled=0x0`. Aucun essai HDMI physique réalisé sur cette configuration.

## Synchronisation

La passerelle attribue une date commune à chaque image selon la cadence choisie à partir de l’heure Unix. Les horodatages OMT utilisent des unités de 100 ns calculées par division entière depuis le numéro absolu. Le récepteur attend par défaut quatre images, soit 133,33 ms à 30 i/s ou 66,67 ms à 60 i/s avant la demande de présentation. Cette réserve réglable par `--delay` absorbe une partie des fluctuations. La latence totale inclut aussi l’âge de la texture, le prochain rafraîchissement et le traitement du projecteur.

Dans le banc KMS à deux sorties, les deux images doivent porter le même numéro. En cas de retard sur une voie, la paire précédente reste affichée. Les images périmées sont éliminées. Le module KMS écrit les tampons arrière puis demande une bascule atomique des deux plans primaires à la verticale, sans option asynchrone. Les deux sorties gardent leurs propres instants de rafraîchissement. Les compteurs de balayage sont observés après chaque bascule. Le programme tente de restituer les plans initiaux à l’arrêt normal, par Ctrl-C ou SIGTERM.

Entre plusieurs Pi, la date cible est commune mais chaque Pi décide localement de maintenir sa dernière paire. Il n’y a pas de verrouillage matériel des balayages (genlock), de décision de maintien partagée entre boîtiers ni de garantie sur la phase optique. Les textures Syphon entrantes peuvent aussi avoir été produites à des instants différents. Pour un panoramique raccordé, préférer des vues issues du même rendu et mesurer les écarts aux raccords.

## Sur le Pi 4 disponible

1. Relier le Mac et le Pi en Ethernet sur un réseau de test. Vérifier 1 000 Mbit/s sur le Pi, l’alimentation et le refroidissement, la mémoire et le système 64 bits. Relever `bash pi/diagnostic.sh` avant et après. Configurer une horloge commune, contrôler l’écart réel avec la référence et viser moins de 1 ms. Le rejet logiciel au-delà d’une seconde sert uniquement à repérer une grosse erreur.
2. Suivre le [démarrage rapide](README.md#essai-ethernet). Commencer avec un seul canal, puis deux, sans HDMI. Tester `--threads 1` et `--threads 2` pour deux voies simultanées. Relever le débit, la charge des quatre cœurs, la température, le bridage éventuel et les pertes. La capacité de décodage H.264 ou HEVC ne préjuge pas du débit VMX logiciel.
3. En console, arrêter les autres lecteurs et vérifier les modes actifs avec `modetest -M vc4 -p`. Identifier le contrôleur KMS grâce aux chemins `/sys/class/drm/card*-HDMI-A-*/status`. Avec un écran, activer un seul HDMI. Avec deux, vérifier deux contrôleurs de balayage distincts. Le module exige 1 920 × 1 080 progressif à 60 Hz exacts sur chaque sortie, déjà actifs. Il refuse le 59,94 Hz, le clonage sur un seul contrôleur et les conflits d’accès. Voir la [documentation Raspberry Pi](https://www.raspberrypi.com/documentation/computers/configuration.html) pour les modes HDMI.
4. Pour ce banc KMS uniquement, ajouter `"fps": 60` dans chaque sortie de la session sur le Mac, redémarrer les émetteurs puis compiler et essayer chaque configuration séparément. Adapter `card1` au diagnostic. Le programme prend temporairement les sorties de la console. Lancer depuis SSH pour garder le contrôle et éviter de masquer les résultats.

```sh
bash pi/build-kms.sh
python3 receiver.py 192.0.2.10 1 --check --seconds 60 --fps 60 --kms /dev/dri/card1
# Après raccordement et activation des deux écrans
python3 receiver.py 192.0.2.10 1 2 --check --seconds 60 --fps 60 --kms /dev/dri/card1
```

5. Passer à 30 minutes puis deux heures seulement après les essais courts. Viser 108 000 puis 432 000 groupes, zéro `holds` (paire manquante), `gaps` (trou de numérotation), `wrong_code` (mauvais pixels), `queue_full` et `vblank_skips` (intervalles sans bascule observés). Les commandes retournent 1 en cas d’anomalie surveillée. Surveiller aussi `late`, `max_wake_ms`, la dérive de l’horloge et la température. Comparer à une scène de spectacle représentative sans `--check`. Un arrêt réseau prolongé met fin à l’essai. Rétablir la liaison puis relancer.
6. Filmer ensemble les deux images, si possible à 240 i/s avec une exposition courte. Comparer les compteurs en début, milieu et fin. En bas de la mire, quatre cases codent le canal, seize le numéro modulo 65 536, bit fort à gauche, blanc = 1. Une rupture horizontale du mouvement dans une image suggère une déchirure (tearing). Confirmer sur plusieurs prises en tenant compte du balayage de la caméra. Un double contour au raccord invite à comparer les numéros. Une traînée visible aussi sur un seul projecteur invite à vérifier l’exposition, le traitement de mouvement et la rémanence. Désactiver l’interpolation sur les appareils de test. Pour mesurer la latence absolue, cadrer également une référence locale du même numéro et tenir compte de son propre délai.

## Décision de dimensionnement

Le [lecteur officiel](https://github.com/openmediatransport/omtplayer/blob/38d2947e051ee5f38282b65f95836cb1e9a6d127/Program.cs) utilise le premier connecteur actif. Le double affichage nécessite le récepteur expérimental. Si un Pi 4 tient deux voies avec marge et sans défaut optique, tester ensuite la synchronisation entre deux boîtiers avant d’envisager quatre décodeurs doubles. Sinon, caractériser le Pi 4 en simple sortie puis le Pi 5. Ne pas engager huit achats sur un essai Mac.

Pour la distribution seule, l’hypothèse de travail exclut Mac et projecteurs. Une réserve de 400 € pour le commutateur, sa liaison 10 Gb/s et le câblage commun laisse strictement moins de 200 € par nœud simple ou 400 € par nœud double, alimentation, refroidissement, boîtier, stockage et liaisons locales compris. Il s’agit de plafonds de conception. Pour huit flux semblables à la mire mesurée, 4 × 416,81 = 1 667,24 Mbit/s utiles en moyenne. Vérifier les pointes des scènes réelles, les huit encodages simultanés et les files du commutateur sur le Mac retenu. Le choix du Mac et toute commande de matériel restent ouverts.

## Régie multistation 0.3.0 et autonomie du Pi 4

Vérifications du 24 décembre 2026, sur un Mac Apple Silicon et un Raspberry Pi 4 avec bureau Wayland. Les deux sorties sont restées en 1080p60. La source des deux mires était un processus distinct de la régie Mac.

- L’annonce Bonjour de la station a été observée sur le Mac et la régie installée a affiché une station, deux écrans et deux réceptions OMT actives.
- Avant la fermeture de l’application Mac, les compteurs d’images présentées indiquaient 355 et 354. Après fermeture et en l’absence de client de pilotage, ils ont atteint 931 et 930, avec le même processus de lecture sur le Pi.
- Après mémorisation des deux routes, le redémarrage du service utilisateur seul a rappelé les deux réceptions en l’absence de la régie. Les compteurs ont repris à 206 et 205 puis atteint 710 et 709 après la reconnexion. Aucun tampon écarté n’a été relevé à ces contrôles. Le rappel a été effacé et les deux mires arrêtées en fin de test.
- Le formulaire SSH de l’application installée a établi sa propre session sur le Pi. L’ancienne connexion du Terminal a été fermée. Le lecteur et la liaison de la régie sont restés actifs.
- Le déploiement des sources de la station depuis l’archive du paquet Mac a été exercé par SSH. Après la coupure de la première connexion partagée, la présence de la nouvelle version, de la sauvegarde et du service actif a été contrôlée sur le Pi. Le bouton de mise à jour et la restauration en cas d’échec restent à valider de bout en bout.
- Les modes HDMI ont été interrogés, avec un contrôle à blanc de la commande de mode courant. Le réseau et les modes effectifs n’ont pas été modifiés. Le démarrage complet du Pi et la reconnexion après une panne secteur restent à tester.
- Les 19 tests Python passent sur le Pi. Sur le Mac, 18 passent et le test de décodage planaire ARM Linux est ignoré. Le test Swift hors ligne vérifie quatre stations et huit affectations simulées, la suppression des doublons, la conservation des voies actives et le rechargement d’une configuration. Il ne valide pas quatre Pi physiques.

Pour reproduire le test de gestion des stations sur un Mac Apple Silicon avec Xcode, depuis la racine du dépôt, exécuter les commandes suivantes.

```sh
mkdir -p build/SwiftCache
swiftc -swift-version 5 -target arm64-apple-macos14.0 -module-cache-path "$PWD/build/SwiftCache" mac/Fleet.swift tests/TestFleet.swift -o build/fleet-test
build/fleet-test
```

## Windows x64 · 25 décembre 2026 · Arborescence 0.3.1

Sur le PC Windows 10 équipé d’un Intel Celeron N5095 et d’un GPU Intel UHD, la compilation SSE4.2 cible la microarchitecture Tremont. La voie AVX2 reste conditionnée à la détection des instructions et de la prise en charge par le système. Le dernier groupe de tranches VMX est traité sur le fil appelant.

### Codec et caméra

Sur une même mire fixe 1080p, les deux compilations donnent des pixels identiques en BGRX et en UYVY. Sur 60 décodages, le temps moyen pour le BGRX avec copie passe de 7,91 à 7,71 ms et celui de l’UYVY de 4,54 à 4,40 ms. Sur 30 encodages, la moyenne passe de 6,77 à 6,65 ms, mais le 95e centile augmente de 6,99 à 7,26 ms. Cette série ne suffit donc pas à établir un gain régulier à l’encodage.

Sur la caméra USB HD Camera en MJPEG 1080p30, FFmpeg a produit 120 images I420 dirigées vers NUL. Le décodage logiciel consomme 2,360 s de processeur en 3,971 s réelles. Quick Sync consomme 0,671 s en 4,094 s réelles. L’économie de 72 % porte sur le temps processeur de FFmpeg pendant cette étape. Un essai distinct de 50 images a validé une profondeur asynchrone de 1. Les indications de plage diffèrent entre décodeurs. Sur une même mire MJPEG pleine plage, le noir et le blanc décodés donnent 0 et 255 dans les deux cas. Un contrôle des couleurs reste nécessaire.

Le test local d’encodage puis décodage Intel sur mire a restitué 8 images sur 8 en H.264 et 8 sur 8 en MJPEG. En exploitation, Quick Sync intervient ici en amont de l’émission, au décodage de la webcam. Le codage réseau reste celui de VMX1 ou du SDK NDI.

La fonction de capture installée sur le PC a ensuite fourni 90 images complètes, soit 279 936 000 octets en 1080p I420. Elle a sélectionné MJPEG QSV automatiquement. La caméra a été libérée sans diffusion sur le réseau.

### Réception de deux flux simultanés

Deux mires animées 1080p30 depuis le Mac, deux fenêtres de 640 × 360 sur un seul bureau Windows de 1280 × 720, sans émission caméra. Chaque mesure dure 10 secondes après 3 secondes de mise en route. La DLL VMX est identique pour les deux rendus. La charge du processus correspond au temps processeur divisé par la durée réelle. La charge système comprend les autres applications, dont TeamViewer.

| Protocole | Rendu | Charge du processus en équivalents cœur | Charge du PC | Images acceptées par DXGI, sorties 1 et 2 | Images écartées par le rendu, sorties 1 et 2 |
|---|---|---:|---:|---|---|
| OMT | Qt | 1,54 | 73,9 % | — | — |
| OMT | Direct3D 11 | 0,76 | 48,6 % | 300 et 300 | 0 et 0 |
| NDI | Qt | 1,72 | 80,6 % | — | — |
| NDI | Direct3D 11 | 1,07 | 54,4 % | 297 et 298 | 1 et 1 |

Sur cette série, le rendu Direct3D réduit la charge du processus d’environ 51 % en OMT et 38 % en NDI par rapport à Qt. Les compteurs de présentation ne mesurent ni les pertes en amont ni le balayage physique. Une série interrompue au redémarrage des mires a été exclue. Restent à vérifier sur la durée les deux sorties physiques en plein écran, la capture simultanée, le décalage entre écrans, les déchirures et la rémanence.

Pour reproduire la mesure sur un réseau de test, lancer sur le Mac dans deux terminaux distincts, depuis le dépôt, en remplaçant les adresses entre chevrons.

```sh
python3 tests/lan.py <IP_MAC> <IP_PC> --seconds 160
python3 tests/compare.py publish NDI --name ArboGPU031 --count 2 --seconds 160
```

Sous Windows, depuis le dossier de la station, remplacer également l’adresse du Mac. Le moteur utilisé doit déjà disposer des autorisations nécessaires sur le réseau privé.

```powershell
Start-Process runtime/pythonw.exe -ArgumentList '-u runtime/bench_x64.py --pair <IP_MAC> ArboGPU031 10' -RedirectStandardOutput pair.log -RedirectStandardError errors.log -Wait
Get-Content pair.log
Get-Content errors.log
```

## Réserves de réception OMT et NDI · 0.3.2 · 25 décembre 2026

Deux séries de 16 mesures avec une mire animée 1080p30 par station, en plein écran. Le Mac alimente simultanément le Raspberry Pi 4 et le PC Intel N5095 en Ethernet. En OMT, chaque station reçoit une mire dédiée. En NDI, les deux stations s’abonnent à la même mire. Une seule sortie physique était détectée par station. Le Pi utilisait HDMI-A-2 à 1920 × 1080 et 60 Hz. Aucune émission caméra ni horloge commune OMT pendant cette comparaison.

Les compteurs sont lus après trois secondes de mise en route et de nouveau dix secondes plus tard. Le Pi compte les présentations confirmées par le compositeur, Windows les soumissions acceptées par DXGI. Une différence d’une image peut venir des bornes du relevé. La colonne « Écartées » compte les rejets ou remplacements du rendu. Elle ne comptabilise pas les pertes éventuelles avant la file. Le temps en file part de l’image prête après décodage et se termine à la demande de rendu. La médiane et le 95ᵉ centile portent sur les 180 dernières demandes. Ces mesures excluent le temps de transport, le décodage et le délai optique.

### Série finale

| Station | Protocole | Mode | Médiane (ms) | P95 (ms) | Cadence (i/s) | Écartées |
|---|---|---|---:|---:|---:|---:|
| PC | NDI | Ultra Low Latency | 0,87 | 1,80 | 26,79 | 0 |
| PC | NDI | Live | 34,56 | 38,28 | 29,97 | 0 |
| PC | NDI | Synchronisé | 67,79 | 72,56 | 29,98 | 0 |
| PC | NDI | Sécurisé | 134,00 | 138,92 | 29,77 | 2 |
| PC | OMT | Ultra Low Latency | 1,02 | 1,90 | 29,97 | 0 |
| PC | OMT | Live | 35,36 | 43,16 | 29,97 | 0 |
| PC | OMT | Synchronisé | 67,44 | 71,98 | 30,07 | 0 |
| PC | OMT | Sécurisé | 134,51 | 139,13 | 30,07 | 0 |
| Pi | NDI | Ultra Low Latency | 0,88 | 1,95 | 29,98 | 0 |
| Pi | NDI | Live | 34,34 | 38,03 | 29,97 | 0 |
| Pi | NDI | Synchronisé | 68,13 | 73,73 | 30,08 | 0 |
| Pi | NDI | Sécurisé | 133,76 | 137,30 | 29,97 | 0 |
| Pi | OMT | Ultra Low Latency | 1,26 | 2,07 | 29,97 | 0 |
| Pi | OMT | Live | 33,81 | 38,36 | 30,07 | 0 |
| Pi | OMT | Synchronisé | 67,83 | 72,39 | 29,97 | 0 |
| Pi | OMT | Sécurisé | 134,28 | 138,72 | 29,97 | 0 |

[Les 36 relevés des trois séries](tests/latence-032.csv) incluent la première version de la file et le contrôle NDI. La première série calait les échéances sur la première image reçue. Le correctif estime la phase sur les 31 dernières arrivées et la corrige au maximum de 0,25 ms par image. Pour les douze cas avec réserve non nulle, la moyenne des écarts absolus entre la médiane mesurée et la réserve théorique passe de 4,83 à 1,04 ms. Les résultats restent sensibles à la charge et au démarrage des récepteurs.

### Contrôle du démarrage NDI

Les deux séries avec trois secondes de mise en route donnent respectivement 269 et 268 soumissions en dix secondes sur le PC en Ultra Low Latency. Pour le contrôle, le Mac a publié une nouvelle mire NDI. Live a précédé Ultra Low Latency. Après huit secondes de mise en route, le PC a soumis 301 images en Live puis 300 en Ultra Low Latency pendant les dix secondes suivantes. Le Pi en a présenté 300 dans chacun des deux cas.

En Ultra Low Latency, le compteur du PC indique 0, 0, 30, 60, 91, 121, 151 et 182 images aux huit premiers relevés espacés d’environ une seconde. Cette observation confirme un délai au démarrage de cette réception. Elle ne permet pas de localiser la cause ni d’attribuer chaque baisse de cadence au démarrage. En exploitation, ouvrir les réceptions en avance et vérifier la cadence avant le passage à l’image.

La dernière série complète en NDI Sécurisé sur le PC a compté deux images écartées au rendu en dix secondes. Les huit mesures du Pi n’ont compté aucun rejet au rendu. Le contrôle final du Pi indique toujours un écran 1080p60 et aucune alerte d’alimentation ni de limitation de fréquence. La durée des essais ne permet pas de conclure à une stabilité sur plusieurs heures ni à une synchronisation optique entre projecteurs.

### Reproduire sur le réseau de test

Utiliser des stations enregistrées au préalable dans la régie Mac, accessibles par SSH, sans flux ni rappel autonome actif. Fermer la régie pendant les essais pour préserver les affectations locales. Le script ouvre la première voie sur le premier écran détecté de chaque station. Il annonce une mire NDI sur le réseau de test et limite chaque émetteur OMT à sa station. Remplacer les adresses de documentation par les adresses Ethernet correspondantes du Mac, du Pi et du PC.

```sh
python3 tests/latency_lan.py 192.0.2.10 192.0.2.11 192.0.2.12
python3 tests/latency_lan.py 192.0.2.10 192.0.2.11 192.0.2.12 --protocol NDI --depth 1 0 --warmup 8 --trace
```

## Pi 4 · Capture UHD 15 i/s en 0.5.0

Essais du 27 décembre 2026 avec la caméra CSI IMX477 du Pi 4, une seule émission, un lecteur sur le Mac et une liaison Ethernet négociée à 1 Gbit/s côté Mac. Les voies de projection restent arrêtées. Le Mac vérifie les en-têtes VMX1, le 3840 × 2160 progressif à 15 i/s et le décodage de chaque image reçue. Aucune image de la caméra n’est enregistrée. Le [tableau des vingt essais OMT](tests/uhd-050.csv) distingue exposition manuelle et automatique, envoi synchrone et double tampon.

### Profils OMT en exposition automatique

| Entrée et profil | Durée Mac (s) | Images décodées | i/s | VMX (Mbit/s) | CPU Pi (%) | Encodage moyen (ms) | Délai médian (ms) | Pertes CSI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4:2:0 LQ | 30,86 | 464 | 15,005 | 52,00 | 49,65 | 34,44 | 54,19 | 0 |
| 4:2:0 SQ | 31,00 | 466 | 15,001 | 79,10 | 52,37 | 35,12 | 62,10 | 0 |
| 4:2:0 HQ | 30,13 | 453 | 14,999 | 153,40 | 57,47 | 38,06 | 84,22 | 0 |
| 4:2:2 HQ, premier passage | 31,19 | 461 | 14,746 | 152,75 | 58,66 | 39,73 | 87,70 | 8 |
| 4:2:2 HQ, deuxième passage | 60,91 | 915 | 15,006 | 156,00 | 60,02 | 39,20 | 87,76 | 0 |

Le mode Auto a sélectionné quatre threads VMX. Les huit pertes du premier essai 4:2:2 coïncident avec deux intervalles où l’attente et l’envoi dépassent 67 ms par image en moyenne. La cause de ces ralentissements reste indéterminée. Le second passage ne suffit pas à valider une exploitation prolongée.

Le débit et la cadence sont calculés entre la première et la dernière image décodées après 2,5 s de mise en régime, sur les intervalles complets. Le débit exclut les en-têtes. Les pertes CSI sont relevées par numéro de séquence depuis l’abonnement jusqu’au dernier relevé du Pi, actualisé environ toutes les deux secondes. Les fenêtres des deux compteurs diffèrent. Le CPU est celui de la station entière. Les moyennes Pi écartent le premier relevé.

Le délai commence juste avant l’encodage sur le Pi et se termine au retour du décodeur BGRX sur le Mac. Pour estimer le décalage entre horloges, on retient le plus court de dix allers-retours de statut SSH et le milieu de cet intervalle. Demi-aller-retour observé de 0,83 à 1,01 ms, sans correction de dérive pendant chaque essai. La mesure exclut l’exposition, le traitement du capteur et l’affichage. L’intervalle P95 du CSV mesure la régularité des arrivées.

### Effet des optimisations

En SQ 4:2:0, les essais à double tampon sur deux, trois et quatre threads donnent respectivement 62,38, 41,72 et 35,12 ms d’encodage moyen. Le Mac décode 14,41, 15,02 et 15,00 i/s. Les séquences CSI comptent 11, 0 et 0 pertes. La durée des essais sur deux et trois threads est de 16 s environ. Les prises successives de la caméra ne garantissent pas des images identiques.

En HQ 4:2:0, avec quatre threads mais un envoi synchrone, le Mac avait décodé 14,17 i/s et le Pi avait signalé 19 pertes. Le double tampon permet au réseau et à l’encodeur de travailler simultanément, avec un seul envoi en cours. Les essais manuels initiaux avaient donné des débits nettement inférieurs aux cibles, y compris en HQ. Il faut comparer les profils sur une même source.

### Fidélité de luminance sur mire

La commande `python3 tests/quality_uhd.py` reproduit le test hors ligne sur Mac après compilation du codec. Chaque profil encode la même mire UHD en 4:2:0, avec dégradé, damiers et bruit déterministe. Après 48 images de stabilisation, les huit images suivantes sont décodées en UYVY. Le PSNR moyen du canal Y, référence 255, vaut 36,00 dB en LQ, 37,54 dB en SQ et 38,99 dB en HQ. Ce test isole le codec. Il ne prédit ni le rendu des couleurs de la caméra ni la qualité perçue en projection.

### NDI principal et aperçu

Le SDK standard intégré règle automatiquement la compression à [l’émission](https://docs.ndi.video/all/developing-with-ndi/sdk/ndi-send). En [réception](https://docs.ndi.video/all/developing-with-ndi/sdk/ndi-recv), le mode principal demande la bande passante haute et le mode aperçu demande la bande passante basse.

Deux séries sur le même trajet Pi 4 → Mac avec la caméra en YUV420 3840 × 2160 à 15 i/s ont donné les cadences suivantes après les 30 premières images.

| Demande du Mac | Définition reçue | Premier essai (i/s) | Deuxième essai (i/s) | Trafic sortant total du Pi, deuxième essai (Mbit/s) |
| --- | --- | ---: | ---: | ---: |
| Principal | 3840 × 2160 | 10,90 | 10,23 | 107,41 |
| Aperçu | 640 × 360 | 15,03 | 15,00 | 12,12 |

Le deuxième essai dure environ 26 s par mode. Les compteurs du Pi indiquent 15 i/s soumises au SDK et aucun saut CSI. Le compteur de pertes interne du récepteur NDI est resté à zéro pour les deux modes. La section suivante examine l’effet du transport réseau sur cet écart. Le trafic réseau inclut les en-têtes et les autres échanges de la station. Il ne se compare pas directement au débit utile VMX. L’aperçu réduit la définition transmise et ne remplace pas un flux UHD pour la projection.

### NDI UHD sur Pi 4 après changement de transport

Essais du 27 décembre 2026 avec la même caméra CSI IMX477, en exposition automatique, sur Ethernet Gigabit. Le Pi 4 exécute le runtime NDI 6.4.0.2 et le Mac la version 6.1.1. Un seul lecteur décode le flux à la fois. Les sorties HDMI sont au repos.

**Diagnostic.** La caméra fournit 15 i/s au SDK du Pi en YUV420. Avec le transport par défaut, le Mac décode 9,62 i/s en BGRX et 9,72 i/s en UYVY. Changer le format de sortie du décodeur apporte peu. En entrée UYVY-CSI et sortie BGRX, le Mac décode 10,42 i/s avec un intervalle maximal de 1,15 s. Le Pi ne signale aucun saut de séquence CSI dans ce dernier essai.

**Comparaison des transports.** En YUV420 vers BGRX, le multi-TCP donne 15,00 i/s et le TCP simple 15,03 i/s sur des fenêtres de 14 s. L’intervalle maximal entre images décodées atteint respectivement 250 et 103 ms. Une deuxième série en YUV420 donne successivement 6,72 i/s par défaut, 15,03 i/s en TCP simple puis 4,53 i/s au retour au réglage par défaut. Dans cette série, le Pi soumet 15 i/s sans perte CSI à chaque passage. Le trafic vidéo UDP observé avec le réglage par défaut disparaît en TCP simple. Les compteurs de saturation UDP du Mac concernent l’ensemble de la machine et continuent de progresser en TCP. Ils ne permettent pas de localiser la cause des interruptions UDP.

**Station installée.** Le service Arborescence 0.5.0 corrigé utilise le TCP simple en émission sur ce Pi 4. La connexion TCP de la station vers le Mac a été vérifiée pendant l’essai. Aucun réglage de compression ou de réception sur le Mac n’a été modifié. La mesure commence après les 45 premières images décodées. Le débit et le CPU sont les moyennes des relevés de la station entière, environ toutes les deux secondes.

| Entrée CSI | Réception Mac | Durée (s) | Images | i/s | Trafic Pi (Mbit/s) | CPU Pi (%) | Pertes CSI | Intervalle P95 / max (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4:2:2 | 3840 × 2160 | 121,83 | 1 827 | 14,988 | 140,87 | 49,61 | 2 | 91,4 / 111,6 |
| 4:2:0 | 3840 × 2160 | 60,61 | 899 | 14,816 | 136,51 | 54,15 | 12 | 93,2 / 301,8 |
| 4:2:0 | Aperçu 640 × 360 | 16,33 | 246 | 15,008 | 9,69 | 48,43 | 0 | 72,0 / 92,3 |

Pour ces trois passages, le SDK du Mac ne compte aucune perte dans sa file de réception. Les pertes CSI correspondent aux numéros de séquence manquants côté Pi depuis le début de l’abonnement, au dernier relevé disponible. En 4:2:2, l’appel d’envoi a généralement pris 32 à 37 ms par image sur les fenêtres observées, contre 43 à 44 ms en 4:2:0 principal. Le Pi ne signale ni sous-tension ni bridage. La différence de cadence se réduit nettement avec le TCP simple, mais les intervalles réels entre images restent variables.

**Deuxième abonnement en 4:2:2.** Après arrêt et relance de SEND, le lecteur ci-dessous a décodé 1 352 images UHD en 90,071 s, soit 14,999 i/s. L’intervalle entre images décodées atteint 92,64 ms au 95ᵉ percentile et 126,07 ms au maximum. Aucun saut d’horodatage supérieur à 100 ms ni aucune perte CSI au dernier relevé. Sur cette installation, privilégier UYVY-CSI 4:2:2 à 15 i/s pour la projection en mode Principal. Ces essais ne couvrent pas les réceptions HDMI simultanées, plusieurs lecteurs ou le fonctionnement sur plusieurs heures.

**Reproduire la mesure sur Mac.** Depuis la régie, choisir la caméra CSI, NDI, 3840 × 2160 à 15 i/s et démarrer SEND. Fermer les autres lecteurs de cette source. Depuis la racine du projet, avec le runtime NDI installé, relever le nom complet et le placer entre guillemets dans la deuxième commande.

```sh
python3 ndi_media.py
python3 tests/ndi_receive.py "NOM DU PI (Nom de la source)" --seconds 90
```

Le lecteur décode chaque image sans conserver les pixels et exclut les trois premières secondes. Ajouter `--preview` pour contrôler l’aperçu séparément. `fps` correspond au nombre d’intervalles divisé par la durée entre première et dernière images mesurées. `advertised` indique la fraction de cadence déclarée. `arrivalP95Ms` et `arrivalMaxMs` décrivent le temps entre deux images décodées sur le Mac. `ptsGaps` dénombre les intervalles entre horodatages NDI dépassant 1,5 fois la période nominale. Il vaut `null` quand les horodatages sont absents ou non croissants. Ce compteur ne mesure ni les pertes du capteur ni la latence de bout en bout. Arrêter SEND après les essais.

## Reconnexion SSH de la régie Mac 0.5.0

Essai du 27 décembre 2026 avec deux stations déjà associées, un Pi 4 et un PC Windows x64, en connexion automatique. Toutes les voies vidéo étaient arrêtées. Les deux stations étaient à nouveau en ligne avant le premier essai. La cause du délai initial reste indéterminée.

1. Après interruption simultanée des deux seules sessions SSH de pilotage, les deux connexions partagées ont disparu. Deux nouveaux processus maîtres SSH ont été constatés au relevé effectué 4,71 s après la coupure. La vue générale affichait de nouveau les deux stations en ligne.
2. Après fermeture de la régie, les deux sessions persistantes ont été fermées et leur absence vérifiée. Le lancement de la régie installée dans Applications a créé deux nouvelles sessions sans saisie de mot de passe. Le bouton **Actualiser** a confirmé le retour des données sur les deux fiches.
3. Les commandes de pilotage, les tunnels de partage d’écran et les serveurs SSH sont indépendants. L’essai a porté uniquement sur la perte des connexions de pilotage. Il ne couvre ni une panne de réseau prolongée ni le redémarrage des clients.

Le contrôle suivant est facultatif. À la racine du dépôt, sur le Mac de régie, il interroge uniquement les sockets de contrôle locaux des stations configurées en connexion automatique. Il ne crée ni ne ferme de connexion.

```sh
mkdir -p build
swiftc -swift-version 5 mac/Fleet.swift tests/CheckSSH.swift -o build/CheckSSH
build/CheckSSH
```

Un identifiant de processus différent permet de confirmer le renouvellement de la session. Une session partagée peut subsister deux minutes après la fermeture de l’application. Pour confirmer la communication de bout en bout, vérifier également dans **Vue générale** que les données de chaque station s’actualisent. Si le chemin du socket est trop long, la régie fonctionne sans partage de session et le diagnostic local ne s’applique pas.

### Mise à jour signée et reprise SSH du build 37

Essai du 27 décembre 2026 sur un Mac Apple Silicon, avec une station Pi 4 et une station Windows x64 associées par clé. La mise à jour du paquet Pi modifiait l’identité de la régie signée ad hoc. Les connexions de cette variante ont expiré sur les deux postes. Les journaux disponibles n’ont pas permis d’attribuer ce délai à un filtre précis.

- Le premier lancement signé Apple Development (build 36) a également connu un délai avant la connexion des deux postes. Après coupure simultanée des deux seules sessions SSH de pilotage, deux nouvelles sessions ont été observées à 4,75 s.
- Le build 37 recompilé a une empreinte de code différente et satisfait la même exigence de signature que le build 36. Les deux sessions SSH de la régie étaient absentes avant le lancement. **Vue générale** a indiqué les deux stations en ligne sans saisie de mot de passe.
- Une nouvelle interruption des deux sessions de pilotage a été suivie du retour des deux connexions avec de nouveaux identifiants de processus au relevé de 4,61 s. La régie a de nouveau affiché les deux stations en ligne. Ces temps incluent l’intervalle entre les relevés.
- Les 15 fichiers de l’archive de mise à jour Pi intégrée au build 37 correspondent aux sources. Le fichier `pi_station.py` installé sur le Pi a la même empreinte que la source incluant le réglage TCP de l’émetteur NDI.

## Webcam USB sur PC Intel en boucle locale, version 0.5.0

Essais du 27 décembre 2026. La webcam DirectShow **HD Camera** est distincte de la carte **USB Video** et de la source virtuelle NewTek. Les demandes de vidéo depuis le Mac ont expiré dans les deux protocoles. Les règles du pare-feu ont été conservées. Les mesures suivantes concernent donc le PC seul, qui capture, encode, décode et affiche en fenêtre. Elles ne mesurent pas la réception sur le Mac.

Dans SEND, sélectionner la webcam en MJPEG 4:2:0, puis NDI ou OMT HQ avec le nombre de threads automatique. Dans RECEIVE 1 sur le même PC, choisir le flux principal de cette caméra, en fenêtre avec une image de réserve. Un passage par combinaison, pendant environ 25 s après les premières statistiques d’émission. Aucune image enregistrée.

| Format demandé | Protocole | Décodage MJPEG | Affichage | Cadence de réception locale (i/s) | CPU global moyen |
| --- | --- | --- | --- | ---: | ---: |
| 1920 × 1080 à 30 i/s | NDI | Intel Quick Sync | D3D11 | 29,63 | 35,5 % |
| 1920 × 1080 à 30 i/s | OMT HQ | Intel Quick Sync | D3D11 | 29,40 | 33,5 % |
| 3840 × 2160 à 15 i/s | NDI | CPU | Qt | 12,4 à 13,0 | 80,2 % |
| 3840 × 2160 à 15 i/s | OMT HQ | CPU | Qt | 12,0 à 13,0 | 85,1 % |

Pour D3D11, la cadence provient du compteur d’images soumises sur la durée mesurée. Le lecteur a écarté 8 images en NDI et 14 en OMT sur ces intervalles. Pour Qt, les plages correspondent aux relevés ponctuels après démarrage. La cadence ne mesure ni les images distinctes du capteur ni le balayage physique de l’écran. Lors de cette première série, le profil automatique Quick Sync était limité au MJPEG 1080p30 de cette webcam. En UHD, le dernier relevé d’émission atteignait 12,88 i/s en NDI et 12,77 i/s en OMT HQ. L’incidence de l’affichage simultané reste à isoler.

## Quick Sync et Direct3D 11 en 4K15

Essais du 27 décembre 2026 sur la même station Windows x64, Celeron N5095 et Intel UHD Graphics. Le lecteur et l’émetteur fonctionnent ensemble sur le PC. Le Mac pilote les voies par SSH. Les essais ne traversent pas le réseau vidéo jusqu’au Mac et ne modifient pas le pare-feu.

### Réglages pour reproduire le test

1. Dans **SEND**, choisir la webcam **HD Camera** n° 0, MJPEG, 3840 × 2160 à 15 i/s, 4:2:0. Lancer NDI ou OMT HQ avec le réglage de threads automatique. Ne pas ouvrir un deuxième lecteur de cette source pendant l’essai.
2. Sur le même PC, dans **RECEIVE 1**, choisir le flux principal de la caméra en fenêtre, avec une image de réserve. Le statut de SEND doit afficher **MJPEG QSV** et celui de RECEIVE **D3D11**. Le lecteur ne demande pas l’aperçu NDI. Les pixels transmis au moteur de rendu sont en UYVY à la définition reçue. Le GPU adapte l’image à la taille de la fenêtre.
3. Après la mise en régime, relever dans les réponses de la station les champs `serverNs`, `frames` et `dropped` de la voie de réception. Calculer la cadence à partir de la variation du compteur `frames` divisée par la durée écoulée. Arrêter la réception puis SEND avant de passer au protocole suivant.

### Mesures intermédiaires

La webcam a fourni 135 images MJPEG en neuf secondes. En isolant le décodage Quick Sync et le transfert des images brutes, la cadence mesurée atteint 15,005 i/s après les 30 premières images. Le test installé `runtime\python.exe runtime\bench_x64.py --usb-uhd` permet de refaire une mesure de capture, SEND arrêté.

Un second tampon permet à FFmpeg de remplir l’image suivante pendant que le SDK NDI ou le codec VMX utilise la précédente. Quick Sync décode le MJPEG de la webcam. L’encodage réseau reste assuré par les codecs respectifs. Avec le rendu Qt, la station affichait encore environ 13 à 14 i/s. En OMT HQ, un lecteur local sans affichage a décodé 378 images en 25,005 s après exclusion des 45 premières images. La sonde sans affichage en NDI a dépassé son délai de démarrage. La comparaison finale utilise le même rendu Direct3D 11 pour les deux protocoles.

### Résultats après mise en régime

Chaque essai commence dix secondes après la demande de réception. La cadence SEND est la moyenne des indications du compteur d’émission relevées toutes les secondes environ. Le nombre d’images soumises et le nombre d’images écartées proviennent des différences entre compteurs Direct3D aux bornes de la mesure. La charge CPU englobe la station entière, capture et réception simultanées comprises.

| Protocole | Durée (s) | SEND (i/s) | Images soumises | Direct3D (i/s) | Écartées | CPU moyen |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| NDI principal | 75,833 | 14,998 | 1 135 | 14,967 | 2 | 76,2 % |
| OMT HQ | 75,808 | 15,001 | 1 136 | 14,985 | 1 | 67,1 % |

En OMT HQ, le codec VMX a utilisé quatre threads, avec 12,63 ms d’encodage moyen par image et 158,12 Mbit/s de données vidéo. En NDI, un relevé de charge globale a atteint 98,8 % pendant une baisse ponctuelle de cadence. Le PC atteint l’objectif d’émission dans les deux cas. OMT HQ a laissé davantage de marge CPU lors de ces essais.

La mesure porte sur les soumissions acceptées par Direct3D. Elle ne contrôle ni les images distinctes du capteur, ni le balayage physique d’un écran 4K, ni la stabilité sur plusieurs heures. Les images de la webcam ne sont pas enregistrées.

Contrôle complémentaire en 1080p30 avec la même webcam et le même rendu. Sur des fenêtres de 12,1 s après cinq secondes de démarrage, Direct3D a accepté 351 images en NDI (29,02 i/s, 11 écartées) et 359 en OMT HQ (29,70 i/s, 3 écartées). Ce contrôle court confirme le fonctionnement des deux chemins 1080p, avec des images écartées surtout en NDI.

## Réception 4K15 sur Mac depuis la webcam USB Windows

Le 27 décembre 2026, la station Windows x64 optimisée et le Mac sont reliés au LAN. Dans SEND, sélectionner **HD Camera** en MJPEG 3840 × 2160 à 15 i/s, 4:2:0. Laisser les réceptions du PC à l’arrêt. Tester successivement NDI principal et OMT HQ. Arrêter SEND entre les deux essais.

Au premier passage, la commande SSH répond et le Mac découvre la source NDI. Le lecteur NDI indique « Source NDI sans vidéo ». En OMT, la connexion TCP au port 6510 expire. Les deux lecteurs comptent zéro image et la station reste en attente d’un abonné. Aucune cadence vidéo ne peut être déduite de ce premier passage. À ce stade, le pare-feu Windows n’a pas été modifié.

Un contrôle séparé sur le Mac avec une mire OMT en boucle locale (3840 × 2160, cadence de test forcée à 15/1 dans le processus émetteur) donne 91 images en 6,002 s après stabilisation, soit 14,996 i/s. Aucun intervalle entre horodatages source ne dépasse 100 ms. Ce contrôle valide le décodage de la mire sur le Mac. Il ne fait intervenir ni la webcam ni la liaison Ethernet.

### Refaire la mesure

Sur le Mac, préparer le codec OMT avec `bash build.sh` et installer séparément le runtime NDI. Depuis la racine du dépôt, remplacer le nom NDI et l’adresse d’exemple par ceux du PC. Exécuter uniquement la commande correspondant au flux en cours.

```sh
python3 ndi_media.py
python3 tests/ndi_receive.py "PC (Caméra PC)" --seconds 75
python3 tests/ndi_receive.py --protocol omt 192.0.2.20:6510 --seconds 75
```

La sonde décode les images en mémoire sans les enregistrer ni les afficher. Elle écarte les trois premières secondes à partir de la première image reçue. Vérifier la définition et la cadence déclarées, puis diviser le nombre d’intervalles par la durée entre première et dernière images retenues. Le 95ᵉ percentile et le maximum des intervalles décrivent la régularité des arrivées après décodage. Le compteur `ptsGaps` repère les écarts entre horodatages source supérieurs à une période et demie. Il reste indéterminé si les horodatages sont absents ou ne progressent pas. Ces valeurs ne mesurent ni la latence de bout en bout ni le rafraîchissement physique d’un écran.

### Liaison Ethernet et règle vidéo

Les deux interfaces Ethernet indiquent 1 Gbit/s. La vérification sur le PC a montré que les règles entrantes TCP et UDP de l’exécutable graphique `Arborescence\runtime\pythonw.exe` désignaient l’ancienne adresse du Mac. Sur ce banc, ces deux règles visent désormais `LocalSubnet`, avec le profil **Privé** et l’interface **Ethernet** du PC. Les valeurs ont été vérifiées dans la configuration enregistrée et dans les règles actives. Les règles SSH restent inchangées.

Ce choix convient à un réseau de régie de confiance dont les adresses peuvent changer. Tout poste du sous-réseau local peut demander la vidéo quand SEND est actif. Le changement de règles est propre au PC d’essai. Le dépôt ne déploie pas ces deux règles.

### Mesures après correction du filtrage

Le PC assure la capture et l’émission. Le Mac reçoit directement les flux sur Ethernet et décode chaque image en mémoire, sans lecteur local sur le PC. Les trois essais utilisent le décodage MJPEG Quick Sync sur le PC et le même chronométrage sur le Mac. La charge CPU et le débit sortant sont des moyennes des relevés de la station Windows, tous processus et flux confondus.

| Passage | Durée (s) | Images décodées | Mac (i/s) | P95 (ms) | Max. (ms) | Écarts PTS > 100 ms | CPU du PC | Sortie PC (Mbit/s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NDI principal 1 | 75,658 | 1 121 | 14,803 | 110,07 | 231,83 | 20 | 50,29 % | 149,92 |
| OMT HQ | 76,046 | 1 142 | 15,004 | 94,73 | 456,81 | 63 | 47,31 % | 162,31 |
| NDI principal 2 | 76,145 | 1 138 | 14,932 | 119,32 | 258,34 | 15 | 47,73 % | 147,46 |

Les trois passages ont fourni des images de 3840 × 2160 avec une cadence déclarée de 15/1. Une consultation des règles Windows a eu lieu pendant le premier passage NDI. La seconde mesure NDI a été réalisée sans cette opération. L’écart entre les deux résultats ne suffit pas à en attribuer la cause à cette consultation.

À 15 i/s, une image est attendue toutes les 66,7 ms. En OMT HQ, la cadence moyenne atteint la cible et 95 % des intervalles mesurés sont inférieurs ou égaux à 94,73 ms. Le plus grand intervalle atteint toutefois 456,81 ms, contre 258,34 ms au maximum sur les deux passages NDI. Aucun des essais ne garantit une projection sans saccades. Les écarts PTS indiquent des irrégularités dans les horodatages reçus. Ils ne permettent pas de compter les paquets perdus ni de localiser la cause des irrégularités.

## Régularité de la réception UHD à 15 i/s

Essais des 27 et 28 décembre 2026 avec la même webcam **HD Camera** en MJPEG et Quick Sync, le Celeron N5095 et le Mac en Ethernet Gigabit. Les mesures portent sur le flux principal NDI et sur les images VMX1 en OMT. Chaque série exclut les trois premières secondes après réception de la première image.

### Localiser une interruption

Sur le PC, le champ `videoStats.timingMs` donne pour chaque étape la moyenne, le 95ᵉ percentile et le maximum en millisecondes sur la dernière fenêtre d’environ deux secondes. Les trois nombres se lisent dans cet ordre. Les relevés Windows UHD utilisent l’horloge monotone locale.

| Champ | Mesure |
| --- | --- |
| `captureInterval` | Intervalle entre deux images brutes complètes en sortie de FFmpeg. Il inclut les effets des attentes en aval. |
| `captureWait` | Temps entre la disponibilité de l’image brute et le début du traitement de cette image. |
| `encode` | Durée de compression par VMX, en OMT. |
| `writeWait` | Temps entre la fin de la compression et le début de l’écriture de l’image, y compris l’attente de l’envoi précédent. |
| `write` | Durée de l’écriture de l’en-tête et de l’image dans la socket TCP. |
| `ndiCall` | Durée de l’appel au SDK NDI sur le PC. Le SDK ne sépare pas ici la compression et l’envoi. |

Sur le Mac, ajouter `--details` aux commandes de réception ci-dessus. Pour OMT, `payloadReadMs` mesure la lecture du corps de l’image après l’en-tête et `vmxDecodeMs` le décodage VMX en mémoire. Le délai de lecture dépend aussi de la disponibilité des données au départ. Les phases peuvent se chevaucher et les machines utilisent des horloges distinctes. Additionner les moyennes ne donnerait pas la latence caméra-écran.

### Essais de transport

En OMT HQ, le corps d’une image a parfois demandé plus de 300 ms de lecture alors que sa décompression prenait moins de 20 ms. Le compteur TCP des octets reçus dans le désordre sur le Mac augmentait pendant ces épisodes. Ces observations situent des interruptions sur le trajet TCP et montrent que le blocage de l’écriture peut retarder l’image suivante. Elles ne permettent pas d’identifier un câble, un adaptateur, un commutateur ou un pilote défaillant.

| Configuration | Durée (s) | Images décodées | i/s | Intervalle P95 (ms) | Maximum (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| OMT HQ initial | 35,353 | 532 | 15,020 | 132,95 | 463,69 |
| OMT HQ, accusés TCP plus fréquents | 35,519 | 501 | 14,077 | 316,15 | 349,61 |
| OMT HQ, tampon à 64 Kio | 35,512 | 513 | 14,418 | 347,66 | 669,40 |
| OMT HQ, tampon à 2 Mio | 35,532 | 537 | 15,085 | 312,85 | 375,56 |
| OMT SQ sans changement TCP | 35,533 | 531 | 14,916 | 351,55 | 431,79 |
| OMT HQ, envoi espacé par blocs de 32 Kio | 60,442 | 903 | 14,923 | 327,17 | 483,66 |
| OMT HQ, envoi espacé par blocs de 8 Kio | 35,669 | 536 | 14,999 | 87,93 | 373,41 |
| OMT HQ, blocs de 8 Kio, contrôle long | 75,735 | 1 137 | 15,000 | 90,66 | 626,03 |
| OMT HQ, version retenue sans espacement | 60,320 | 909 | 15,053 | 93,05 | 464,20 |
| NDI principal | 60,147 | 898 | 14,913 | 113,60 | 231,49 |

Le réglage de la socket du Mac reste inchangé. Les essais successifs ne contrôlent pas la charge du réseau. L’espacement des écritures de 8 Kio est expérimental et désactivé par défaut. Pour le tester, définir `ARBO_OMT_PACING=1` dans l’environnement de la station Windows avant son lancement. Il concerne les envois OMT 3840 × 2160 à 15 i/s vers une autre machine. Le résultat sur 75 s montre qu’un meilleur P95 peut coexister avec une interruption plus longue. Sur ce passage, le plus grand intervalle atteint 626 ms, avec environ 616 ms de lecture et 10 ms de décodage sur l’image qui suit la pause.

Sur le dernier passage OMT de 60 s, le PC a consacré en moyenne 14,72 ms à la compression VMX et 46,18 ms à l’écriture TCP, qui a atteint 440,38 ms. Les intervalles entre sorties FFmpeg atteignent 409,94 ms sous cette charge. Le Mac a décodé les images en 9,98 ms en moyenne, délai entre réception du corps complet et remise des pixels à la sonde. Sur le passage NDI, l’intervalle moyen en sortie de FFmpeg est de 66,47 ms et l’appel SDK a pris 14,48 ms en moyenne. Les moyennes côté PC sont les moyennes non pondérées de 30 fenêtres distinctes en OMT et de 31 en NDI.

Sur le PC, le profil TCP de la connexion vidéo indiquait `MinRto = 300`. Cette valeur en millisecondes du [délai minimal de retransmission TCP de Windows](https://learn.microsoft.com/en-us/powershell/module/nettcpip/set-nettcpsetting#-minrtoms) concorde avec de nombreuses lectures bloquées environ 300 ms. La correspondance ne prouve pas une retransmission pour chaque interruption. Pour cette première série, aucun paramètre réseau global n’a été modifié.

### Réserve de lecture

Le lecteur à horloge locale recalait toute la file dès qu’une image s’écartait d’une demi-période du calendrier. Il utilise maintenant la réserve sélectionnée avant de déplacer les échéances. Une image hors délai peut partir immédiatement. L’avance reste plafonnée à une demi-période en plus de la réserve. Le lecteur repart sur une nouvelle origine après une interruption supérieure à une seconde plus une période ou après un changement de cadence. Le mode sans réserve et le calage sur horloge OMT restent inchangés.

Le tableau donne le nombre d’intervalles **programmés** supérieurs à 100 ms lors de la relecture des mêmes arrivées par les deux versions du planificateur. Les colonnes correspondent aux deux derniers passages de 60 s ci-dessus. La simulation utilise les horodatages du décodage, sans écran ni limite de mémoire vidéo. Elle ne mesure pas les images effectivement présentées.

| Réserve à 15 i/s | OMT avant | OMT après | NDI avant | NDI après |
| --- | ---: | ---: | ---: | ---: |
| 0 image, immédiat | 38 | 38 | 100 | 100 |
| 1 image, 67 ms | 38 | 35 | 102 | 4 |
| 2 images, 133 ms | 38 | 35 | 102 | 2 |
| 4 images, 267 ms | 38 | 9 | 102 | 1 |

En simulation seulement, huit images de réserve (533 ms) abaissent le compteur à zéro sur le dernier passage OMT de 60 s. Sur le passage de 75 s avec espacement des envois, sept intervalles dépassent encore 100 ms avec cette même réserve. La réserve fixe de huit images reste expérimentale. Les valeurs de réserve sont nominales et ne représentent pas la latence complète.

Un dernier contrôle de la commande `--details` sur les deux flux donne 220 images en 15,043 s en OMT (14,558 i/s) et 217 en 15,001 s en NDI (14,399 i/s). Ces fenêtres courtes confirment la variabilité de la cadence. Elles ne sont pas agrégées avec les mesures d’une minute.

### Réserve adaptative et profil TCP

Dans `simulatedPlayout`, la clé `6` correspond au mode adaptatif. En répétant les deux traces de 60 s, on obtient cinq intervalles supérieurs à 100 ms en OMT et zéro en NDI. Par rapport à la réserve de quatre images, l’attente moyenne simulée passe de 184 à 284 ms en OMT et de 163 à 122 ms en NDI. En boucle locale sur Windows, avec la webcam USB et le rendu Direct3D 11 en fenêtre, la station a soumis 227 images NDI en 15,136 s et 230 images OMT en 15,175 s, sans image écartée sur ces deux fenêtres.

Windows 10 Pro a refusé la sélection du profil Datacenter par port puis comme profil global. Le profil Internet a été vérifié sur la connexion OMT initiale et reste le profil global après les essais. Aucun résultat n’est attribuable à Datacenter.

### Après redémarrage du hub et du Mac le 28 décembre 2026

Sur le Mac, le même adaptateur Ethernet est passé de 480 Mbit/s à 5 Gbit/s côté USB et de 1 à 2,5 Gbit/s côté Ethernet. La vitesse de liaison du Mac ne mesure pas le débit du trajet complet. La webcam, le décodage MJPEG Quick Sync sur le PC et les paramètres OMT HQ sont restés identiques. Les trois premières secondes sont exclues. Les intervalles séparent deux images décodées sur le Mac.

| OMT HQ | Durée (s) | Images | i/s | P95 (ms) | Maximum (ms) | Intervalles > 100 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Avant | 48,553 | 733 | 15,076 | 312,27 | 467,64 | 39 |
| Après | 48,609 | 730 | 14,997 | 83,00 | 177,55 | 5 |

Sur les fenêtres de télémétrie relevées côté PC, le maximum d’écriture TCP passe de 450,24 à 2,88 ms. Côté Mac, la lecture du corps d’une image passe de 450,39 à 15,50 ms au maximum. Sur le plus long intervalle restant (177,55 ms), les horodatages à la source sont déjà espacés de 168 ms. Ces mesures orientent la suite vers la capture sur le PC. Les redémarrages et les deux changements de vitesse simultanés empêchent d’isoler l’effet du seul hub.

Après redémarrage, le flux principal NDI fournit 731 images en 48,680 s, soit 14,996 i/s. Le 95ᵉ percentile des intervalles atteint 86,07 ms et le maximum 115,05 ms. Sept intervalles dépassent 100 ms. Les compteurs d’erreurs et de rejets de l’interface Ethernet du Mac sont restés à zéro pendant les deux essais.

En rejouant les deux traces après redémarrage, une réserve fixe de deux images donne zéro intervalle supérieur à 100 ms pour les deux protocoles. L’attente moyenne simulée atteint 132,58 ms en OMT et 131,59 ms en NDI. Avec une seule image de réserve, un intervalle OMT dépasse le seuil (111,66 ms), aucun en NDI. Ces valeurs concernent la planification du rendu, sans mesure optique de l’écran.

### Piste ouverte · temporisation de retransmission TCP de Windows

Sur ces deux traces OMT, `tests/ndi_receive.py --protocol omt --details` permet de rapprocher les intervalles de réception, le temps de lecture du corps de l’image et les écarts entre horodatages à la source. Le bloc `omtStalls` utilise un seuil fixe de 100 ms pour comparer les essais UHD 15 i/s. Les deux dernières colonnes peuvent se recouper. En cas d’horodatage absent ou discontinu dans le sens décroissant, la dernière mesure vaut `null`.

| Trace | Lectures de 300 ms inclus à 320 ms exclus | Intervalles > 100 ms | Dont lecture > 100 ms | Dont écart des horodatages > 100 ms |
| --- | ---: | ---: | ---: | ---: |
| Avant | 37 sur 733 | 39 | 38 | 1 |
| Après | 0 sur 730 | 5 | 0 | 5 |

La concentration autour de 300 ms est compatible avec la valeur minimale de retransmission observée pour Internet. Le temps de lecture sur le Mac ne suffit pas à compter les retransmissions du PC. En cas de récidive, relever le profil effectivement appliqué pendant le flux OMT sur le port de la station. Exemple PowerShell en lecture seule pour le port 6510.

```powershell
Get-NetTCPConnection -LocalPort 6510 -State Established | ForEach-Object {
    $connection = $_
    $connection | Select-Object LocalPort, RemoteAddress, OwningProcess, AppliedSetting
    if ($connection.AppliedSetting) {
        Get-NetTCPSetting -SettingName $connection.AppliedSetting |
            Select-Object SettingName, MinRto, DelayedAckTimeout, CongestionProvider
    }
}
```

Le contrôle côté émetteur relève sur la même socket OMT les variations de `TimeoutEpisodes`, `BytesRetrans` et `FastRetrans` avec [SIO_TCP_INFO](https://learn.microsoft.com/en-us/windows/win32/api/mstcpip/ns-mstcpip-tcp_info_v0). Les relevés ci-dessous conservent le même port, le même profil vidéo et la même liaison USB. Une comparaison de profils exige deux valeurs distinctes de `AppliedSetting` observées en cours de transmission. Sur Windows 10, [Set-NetTCPSetting](https://learn.microsoft.com/en-us/powershell/module/nettcpip/set-nettcpsetting) classe notamment `MinRtoMs` et `DelayedAckTimeoutMs` en lecture seule.

### Mesures TCP sur la station Windows

Le 28 décembre 2026, webcam USB HD Camera sur PC Intel, MJPEG Quick Sync, OMT HQ 3840 × 2160 à 15 i/s, quatre threads VMX. Ethernet à 1 Gbit/s côté PC et 2,5 Gbit/s côté Mac, USB à 5 Gbit/s côté Mac. Un seul abonnement vidéo. Essais successifs sur un réseau en exploitation. Les débits et les temps rapportés concernent ce matériel.

Le profil de la connexion vidéo est resté **Internet**. Windows 10 Pro a refusé la sélection globale de **Custom** et la réduction du minimum de retransmission à 80 ms. Le profil Datacenter avait déjà été refusé. Deux variantes globales ont été appliquées séparément et vérifiées, le rythme Windows `always` et CTCP. Retour à CUBIC et au rythme `off` entre les essais. Les trois tailles indiquent la quantité de données par écriture de l’application.

La sonde Mac exclut les trois premières secondes. La lecture moyenne porte sur le corps de l’image OMT. Les deux dernières colonnes proviennent du dernier relevé de la socket Windows, échantillonnée toutes les deux secondes environ. Elles incluent le démarrage et peuvent exclure la fin du passage. Le pourcentage correspond à `100 × BytesRetrans / BytesOut`. Les compteurs de retransmission du PC ne mesurent pas les pertes d’images.

| Émission | Durée Mac (s) | Images | i/s | Lecture moy. (ms) | Intervalle max. (ms) | Octets retransmis (%) | Expirations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct, CUBIC | 36,857 | 554 | 15,004 | 14,11 | 376,34 | 0,206 | 2 |
| Direct, CUBIC et rythme Windows permanent pendant le test | 36,219 | 544 | 14,992 | 13,45 | 383,26 | 0,206 | 2 |
| Direct, CTCP | 36,509 | 548 | 14,983 | 14,98 | 360,93 | 0,177 | 1 |
| 32 Kio, CUBIC | 36,318 | 546 | 15,006 | 22,70 | 196,35 | 0,040 | 0 |
| 8 Kio, CUBIC | 36,511 | 548 | 14,982 | 50,37 | 147,76 | 0 | 0 |
| 16 Kio, CUBIC | 65,734 | 987 | 15,000 | 25,29 | 165,24 | 0 | 0 |
| Direct, CUBIC, contrôle | 36,422 | 547 | 14,991 | 13,53 | 374,92 | 0,227 | 1 |
| 16 Kio, CUBIC, contrôle | 45,598 | 685 | 15,001 | 25,18 | 172,07 | 0,00016 | 0 |

Sur le premier passage direct, le compteur Windows passe de zéro à deux épisodes d’expiration dans la fenêtre où le Mac relève deux attentes proches de 300 ms pendant la lecture. Au contrôle en direct, une nouvelle expiration coïncide avec le retour d’une attente de 300,79 ms. La télémétrie confirme un problème de retransmission même après le redémarrage du hub, sans identifier le composant à l’origine du phénomène.

**Choix retenu** — Dans SEND, Automatique utilise des écritures de 16 Kio en UHD 15 i/s OMT HQ sur le réseau depuis Windows. Le premier relevé donne zéro octet retransmis sur 1 349 021 399, le second 1 460 octets sur 935 857 148, avec une retransmission rapide et aucune expiration. La lecture prend environ 11 à 12 ms de plus qu’en direct. Les réglages globaux du PC sont revenus à Internet, CUBIC, rythme désactivé, temporisation minimale de retransmission de 300 ms et délai d’accusé de réception de 40 ms.

Les deux traces à 16 Kio comportent encore 19 et 16 intervalles supérieurs à 100 ms. Aucun ne correspond à une lecture du corps de l’image supérieure à 100 ms. Dans chaque passage, dix coïncident avec un écart de plus de 100 ms entre horodatages à la source. À la relecture simulée avec une seule image de réserve, aucun intervalle planifié ne dépasse 100 ms. L’attente moyenne simulée atteint respectivement 70,55 et 68,40 ms. Il reste à vérifier le rendu sur écran et la tenue sur une longue durée.

Contrôle distinct en NDI principal après mise à jour de la station Windows, avec la même webcam et Quick Sync. Le Mac a décodé 382 images en 25,394 s (15,003 i/s). L’intervalle P95 atteint 92,00 ms et le maximum 212,60 ms. Les compteurs de la socket OMT et l’espacement des écritures OMT ne s’appliquent pas au SDK NDI.

## Diffusion OMT et NDI sur deux lecteurs en 0.6.0

Essais du 28 décembre 2026. La caméra CSI du Pi 4 et la webcam USB du PC Intel ont émis successivement sur le LAN. Deux lecteurs indépendants sur le même Mac ont décodé la même source en mémoire, sans enregistrement. Le deuxième lecteur a rejoint le premier après deux secondes. Trois secondes plus tard, le banc a commencé une mesure d’environ huit secondes. Pour chaque lecteur, la cadence vaut le nombre d’intervalles entre images divisé par la durée entre première et dernière image reçues. La colonne « PTS communs » compte les horodatages de présentation reçus par les deux lecteurs dans la fenêtre. Un décalage d’une image au bord de la fenêtre est possible. Le débit OMT est la somme des écritures récentes des deux connexions, relevée en fin de fenêtre.

| Station et format | Lecteur A (i/s) | Lecteur B (i/s) | Images A et B | PTS communs | OMT total (Mbit/s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pi 4 OMT SQ 1080p30 | 30,016 | 30,018 | 240 et 240 | 240 | 208,40 |
| PC OMT SQ 1080p30, essai 1 | 29,969 | 29,968 | 240 et 240 | 240 | 207,10 |
| PC OMT SQ 1080p30, essai 2 | 29,942 | 29,939 | 240 et 240 | 240 | 206,25 |
| Pi 4 OMT SQ 2160p15 | 15,008 | 15,005 | 120 et 120 | 120 | 160,01 |
| PC OMT SQ 2160p15 | 15,072 | 15,072 | 121 et 121 | 121 | 154,44 |
| Pi 4 NDI 1080p30 | 29,986 | 29,963 | 241 et 240 | 240 | — |
| PC NDI 1080p30 | 29,452 | 29,739 | 236 et 238 | 234 | — |

En OMT, une première série avec une seule image en attente par lecteur a donné notamment 234 et 240 images sur le PC en 1080p30. Six images avaient été écartées. Deux répétitions ont montré des résultats variables, dont une pointe de 23 rejets cumulés dès le démarrage. Avec la file courte adaptée aux rafales USB sous Windows, les cinq passages OMT du tableau ont compté zéro rejet au relevé final. Ces essais courts ne garantissent pas la tenue en exploitation continue. Les deux mesures NDI précèdent cet ajustement propre à OMT. Le SDK NDI donne le nombre de connexions. Les débits globaux de la machine ne permettent pas d’isoler NDI.

Sur les deux stations, le nombre de lecteurs est passé de zéro à deux, puis à un. Après fermeture du premier, le second a continué à recevoir des images. Tous les essais se sont terminés avec SEND arrêté. Les tests de boucle locale dans `tests/test_omt_fanout.py` vérifient aussi huit abonnements TCP, le désabonnement et la reprise, l’isolement d’un lecteur ralenti et la limite de la file. Ils ne mesurent pas huit décodages UHD simultanés.

Sur le Mac, le diagnostic a retrouvé les deux stations après relance de Bonjour et vérifié la connexion au port OMT du PC pendant la diffusion. Le test séparé de mire locale `tests/loop.py` en 1080p30 a manqué 13 images sur un premier passage de six secondes. Sur deux passages successifs de dix secondes dans les mêmes conditions de test, la version antérieure a décodé 295 images et la version 0.6.0 en a décodé 300, sans trou ni erreur de mire. Cette comparaison ne suffit pas à attribuer les écarts à une cause précise.

Les contrôles mobiles portent sur la compilation, les tests hors ligne du modèle et la vérification de la version installée. Une réception vidéo dans une application tierce sur iOS ou iPadOS reste à vérifier séparément.
