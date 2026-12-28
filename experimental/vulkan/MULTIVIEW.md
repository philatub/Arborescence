# Multiview Metal dans Arborescence Régie 0.7.0

## Utilisation en régie

Sur Mac Apple silicon, sous macOS 14 ou ultérieur, ouvrir **Multiview** dans la barre latérale. Chaque voie accepte le flux principal 3 840 × 2 160 progressif à 15 i/s en SDR. La conversion repose sur la matrice BT.709 à niveaux vidéo. Les écrans de projection et les sorties des stations conservent leurs propres réglages.

1. Démarrer **SEND** sur les stations. Sélectionner la caméra, le format et la cadence. En OMT sur Windows, choisir le profil TCP adaptatif pour reproduire les essais.
2. Dans **Multiview**, cliquer sur **Actualiser**. Choisir OMT ou NDI sur chaque voie, puis sélectionner la source. Une voie peut rester vide. En OMT, on peut saisir directement une adresse IPv4 suivie du port, généralement 6510. En NDI, on peut saisir le nom complet. Le lecteur NDI utilise la bibliothèque installée sur le Mac dans `/usr/local/lib/libndi.dylib`.
3. Cliquer sur **Ouvrir l’aperçu**. Pour examiner une source, utiliser le bouton d’agrandissement en haut de sa voie. Les deux réceptions continuent pendant l’agrandissement et lors de la navigation dans les autres pages.
4. Cliquer sur **Arrêter l’aperçu** avant de modifier les sources. Pour couper les caméras, arrêter séparément les émissions dans **SEND**.

Le débit en i/s de chaque voie mesure le décodage. La file indique le nombre d’images décodées en attente. L’attente en millisecondes s’étend de la mise en file à la fin de la conversion GPU. La réserve commune varie de 1 à 6 images. L’écart estimé compare les horodatages des deux sources recalés sur l’horloge du Mac. Une mesure de synchronisation optique exige une référence commune filmée.

## Réception

Un lecteur TCP par voie OMT reçoit la totalité de chaque paquet, puis le confie au décodeur VMX. La file peut retenir quatre images complètes, en plus de celle en cours de réception et de celle en cours de décodage. Le décodeur consomme immédiatement les images disponibles. En cas de saturation, le lecteur libère la plus ancienne image en attente. Si une image plus récente est disponible, une attente supérieure à 100 ms avant le décodage entraîne aussi l’abandon de l’ancienne image. Ce délai concerne uniquement la file de paquets complets.

VMX écrit directement dans les tampons UYVY partagés avec Metal. En NDI, une copie libère rapidement l’image du SDK. Chaque voie dispose de neuf tampons décodés. Une commande Metal commune convertit les deux images en textures BGRA de pleine définition. Les deux vues affichent ces textures sans rapatriement des pixels sur le processeur. Quand une source manque, l’autre peut continuer seule. Le moniteur signale l’interruption et conserve la dernière texture disponible.

## Protocole de mesure

Essais du 28 décembre 2026 avec les applications installées. La voie A reçoit la caméra CSI IMX477 du Pi 4 en YUV420. La voie B reçoit la webcam USB du PC Intel en MJPEG décodé par Quick Sync. Les deux stations appliquent le miroir Vulkan. Les essais OMT utilisent le profil SQ, quatre fils d’encodage par station et la régulation TCP adaptative sur Windows. Chaque essai utilise deux flux du même protocole. Les émissions s’arrêtent entre les essais. Aucun enregistrement vidéo.

Le mode de mesure ouvre les deux vues Metal de l’application Mac. Le chronomètre part quand chaque voie a soumis au moins quinze images à l’affichage. Les compteurs de chaque essai couvrent ensuite 600 secondes. Les instants de décodage, de conversion et d’envoi à l’affichage peuvent tomber de part et d’autre des limites de mesure.

- **Décodées** compte les images remises à la file de présentation.
- **Renouvelées** compte les textures actualisées après la fin des commandes de conversion Metal.
- **Soumises** compte les commandes de présentation envoyées aux deux vues, par voie. La mesure ne vérifie pas le balayage physique d’un écran.
- **Écartées avant VMX** compte les images complètes abandonnées dans la file OMT du Mac. Le compteur général des images écartées inclut aussi les abandons après décodage.
- **Pauses** compte les intervalles strictement supérieurs à 200 ms entre deux renouvellements de texture.
- **Cycles conjoints** indique la proportion des cycles de présentation qui renouvellent les deux textures ensemble. Le dénominateur inclut les échéances manquées par le Mac.

## Résultats

Les deux protocoles ont fourni les deux images simultanément, avec des interruptions mesurables. Aucune des quatre voies des essais finaux ne tient 15 nouvelles images par seconde sur toute la durée. L’écart entre les protocoles est faible sur la proportion de cycles conjoints. Le NDI a présenté moins de pauses de plus de 200 ms.

| Essai | Source | Décodées | Renouvelées | Soumises | Soumises en i/s | Écartées avant VMX | Pauses |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 · OMT, une image en attente | Pi 4 | 7622 | 7611 | 7611 | 12,684 | 1358 | 173 |
| 1 · OMT, une image en attente | PC Intel | 7661 | 7625 | 7625 | 12,707 | 1329 | 182 |
| 2 · NDI | Pi 4 | 8756 | 8704 | 8692 | 14,487 | — | 22 |
| 2 · NDI | PC Intel | 8919 | 8825 | 8815 | 14,692 | — | 26 |
| 3 · OMT, quatre images maximum | Pi 4 | 8767 | 8758 | 8751 | 14,585 | 207 | 49 |
| 3 · OMT, quatre images maximum | PC Intel | 8730 | 8677 | 8671 | 14,452 | 178 | 62 |

Le premier essai OMT atteint 7 354 cycles conjoints sur 9 002 (81,69 %). Le NDI en atteint 8 557 sur 8 995 (95,13 %). Le second essai OMT en atteint 8 534 sur 9 004 (94,78 %). Les nombres de cycles diffèrent légèrement car la réserve adaptative déplace les échéances.

**Limite de la comparaison OMT.** Pendant la cinquième minute du premier essai, le Mac n’a décodé que 84 et 95 images. Un relevé de charge système effectué juste après cette minute indiquait une moyenne sur une minute de 272,91. La cadence est revenue au-dessus de 14,89 i/s sur chaque voie durant les quatre dernières minutes. La charge et les conditions TCP ont varié entre les essais. La baisse du nombre d’images écartées avant VMX est observée sur ces deux exécutions. La part imputable au seul changement de file reste à isoler.

**Origine des pertes.** Lors du dernier relevé du PC, environ 15 secondes avant la fin de la mesure OMT finale, le compteur de la connexion indiquait 42 417 279 octets retransmis pour 5 623 835 676 octets sortants (0,75 %), 28 épisodes d’expiration TCP et 90 images écartées dans la file d’émission. Ces compteurs débutent à la connexion, avant la fenêtre du Mac. Ils ne s’additionnent pas avec les pertes du lecteur. En NDI, le Pi indiquait 232 pertes de capture CSI au dernier relevé. Le contrôle en cours d’émission indiquait 59,9 °C et aucun indicateur de sous-tension ou de bridage. Ces relevés ne suffisent pas à attribuer toutes les pauses à une cause unique.

Les deux sorties HDMI du Pi, le fonctionnement mixte OMT et NDI sur une même mosaïque, la latence de bout en bout et la synchronisation physique des projecteurs restent à vérifier séparément.

## Reproduire les essais

Depuis la racine du dépôt, exécuter `bash mac/compile.sh` pour préparer l’application. Le test `bash tests/multiview.sh` vérifie la gestion des rafales, la remise à zéro de l’horloge, le refus d’un format incompatible, la reconnexion après une coupure et la fermeture pendant une lecture. Il utilise une mire et la boucle locale.

Démarrer les deux émissions sur le réseau de test. Laisser les deux vues visibles pendant les mesures. Les commandes suivantes concernent uniquement la réception. Utiliser les adresses des interfaces vidéo et, pour NDI, le nom de caméra entre parenthèses dans l’annonce, sans les parenthèses. Changer les deux émissions entre les commandes. Dans cet exemple, les variables IP sont déjà définies dans le terminal.

```sh
regie=build/Arborescence.app/Contents/MacOS/Arborescence
"$regie" --measure-pair OMT 600 "$IP_PI:6510" "$IP_PC:6510" "$IP_PI" "$IP_PC" > build/omt.log
"$regie" --measure-pair NDI 600 "Caméra Pi" "Caméra PC" "$IP_PI" "$IP_PC" > build/ndi.log
python3 experimental/vulkan/analyze_multiview.py build/omt.log build/ndi.log > build/essais.tsv
```

Le fichier [multiview.tsv](multiview.tsv) regroupe les trois essais dans leur ordre d’exécution. Chaque ligne de minute utilise les écarts entre deux relevés cumulatifs successifs. Les deux lignes de total par essai utilisent la fenêtre complète. Les compteurs communs figurent sur les deux voies. Les écarts d’arrondi proviennent de la durée réelle de chaque intervalle.
