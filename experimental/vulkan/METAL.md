# Réception simultanée 4K15 sur Metal

Essais du 28 décembre 2026 sur la branche expérimentale Vulkan. [Détail par minute](metal.tsv) · [Référence à deux images de réserve](DUO.md)

Le Mac reçoit simultanément le Raspberry Pi 4 et le PC Intel sur la même interface Ethernet. Le Pi utilise la caméra CSI IMX477. Le PC décode le MJPEG de la webcam USB avec Quick Sync. Les deux stations appliquent le miroir Vulkan. Elles envoient le flux principal en 3 840 × 2 160 progressif à 15 i/s en SDR. Chaque protocole a sa propre fenêtre de 600 s après cinq secondes de mise en régime commune. Pour la validation finale, le test OMT SQ précède le test NDI.

## De la réception aux textures

Une voie reçoit nominalement 9 000 images. La colonne « Décodées » compte les images disponibles avant leur passage en file. La colonne « Renouvelées » compte les nouvelles textures après achèvement de la commande GPU. Les deux compteurs ont des limites de fenêtre distinctes pour une même image. Les pauses mesurent les intervalles strictement supérieurs à 200 ms. L’attente va de la mise en file à la fin de la commande Metal.

| Flux | Décodées | i/s | Pauses au décodage | Renouvelées | Pauses en sortie | Max. sortie (ms) | Attente médiane (ms) | Débordements |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NDI · Pi 4 | 8984 | 14,9733 | 9 | 8960 | 3 | 268,15 | 178,76 | 0 |
| NDI · PC Intel | 8990 | 14,9833 | 33 | 8891 | 14 | 272,97 | 181,2 | 0 |
| OMT · Pi 4 | 8550 | 14,25 | 164 | 8458 | 92 | 850,85 | 325,35 | 0 |
| OMT · PC Intel | 8872 | 14,7867 | 161 | 8713 | 41 | 778,77 | 357,14 | 0 |

## Échéances communes

Un cycle traité peut renouveler les deux textures, une seule ou aucune. Une texture sans nouvelle image conserve son contenu. Les cycles sautés correspondent aux échéances déjà dépassées quand le Mac reprend le traitement. Le dénominateur du pourcentage est le nombre de cycles traités. Le nombre d’échéances peut varier légèrement autour de 9 000 quand la réserve change.

| Protocole | Cycles traités | Deux nouvelles images | Part (%) | Pi seul | PC seul | Aucune | Sautés |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NDI | 8997 | 8860 | 98,48 | 100 | 31 | 6 | 5 |
| OMT | 8966 | 8320 | 92,8 | 138 | 393 | 115 | 34 |

Le P95 est la valeur que 95 % des observations ne dépassent pas. Le temps GPU porte sur les commandes exécutées. Le temps de rendu inclut la soumission et l’attente de leur achèvement. Le pourcentage CPU correspond au processus entier, avec 100 % pour un cœur. Les écarts ne concernent que les cycles où les deux images sont nouvelles.

| Protocole | GPU moy. (ms) | GPU P95 (ms) | Rendu P95 (ms) | PTS bruts P95 (ms) | Écart estimé médian (ms) | Écart estimé P95 (ms) | CPU (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NDI | 1,509 | 2,142 | 10,207 | 232,459 | 18,957 | 51,851 | 98,21 |
| OMT | 1,915 | 3,664 | 20,35 | 242,938 | 20,445 | 62,772 | 66,74 |

Le récepteur estime le décalage entre chaque horloge source et celle du Mac à partir du dixième percentile des écarts entre horodatage et arrivée. Il limite les corrections lentes à 0,25 ms par image après les quinze premières et lisse la phase à la cadence nominale. Ce calcul inclut les délais de transport et de traitement propres à chaque voie. Il ne prouve pas une exposition simultanée des capteurs. La sortie du banc correspond à deux textures hors écran. La latence optique, le balayage des écrans et le déchirement d’image restent à mesurer.

## Correction des pauses prolongées

Une première série de 600 s par protocole avec Metal a mis en évidence une faiblesse de la sélection des images. Pendant une pause de 3,01 s en OMT sur la voie du Pi, le Mac avait décodé 19 images. Toutes avaient dépassé le délai accepté par le synchroniseur. Sur la voie du PC, la pause maximale atteignait 2,70 s. La sélection conserve désormais la plus récente des images disponibles si toutes sont en retard. Le lecteur ne maintient l’ancienne texture que si aucune image ne peut être présentée. Lorsqu’une seule source est en retard, la continuité de la vidéo peut donc prendre le pas sur l’alignement temporel strict.

En NDI, le lecteur a présenté 2 images du Pi et 8 du PC avec plus de 100 ms de retard sur le curseur commun. En OMT, le lecteur a présenté 199 images du Pi et 116 du PC avec plus de 100 ms de retard sur le curseur commun. Les tableaux de synthèse et le fichier de mesures correspondent à deux nouveaux essais complets après correction.

### Les quatre essais complets dans leur ordre d’exécution

| Lecteur | Protocole | Décodées Pi | Décodées PC | Cycles conjoints / traités | Pause max. Pi (ms) | Pause max. PC (ms) | Pauses > 200 ms Pi | Pauses > 200 ms PC |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial | NDI | 8968 | 8967 | 8817 / 8996 | 516,79 | 399,83 | 7 | 20 |
| Initial | OMT | 8854 | 8887 | 8549 / 8970 | 3010,63 | 2698,59 | 38 | 35 |
| Corrigé | OMT | 8550 | 8872 | 8320 / 8966 | 850,85 | 778,77 | 92 | 41 |
| Corrigé | NDI | 8984 | 8990 | 8860 / 8997 | 268,15 | 272,97 | 3 | 14 |

Les quatre séries durent chacune dix minutes. Le premier essai OMT comptait quatre expirations TCP et le second onze. Le temps de pause maximal du lecteur OMT a diminué après correction sur les deux voies. Les pauses de plus de 200 ms sont toutefois plus nombreuses. La moyenne des relevés de charge à une minute du Mac est passée de 41,3 à 52,4 entre les deux séries OMT. Sur la dernière série NDI, elle était de 22,4. Ce sont des indices de charge du système entier, distincts des pourcentages CPU du récepteur. Ces conditions empêchent de conclure à la supériorité générale d’un protocole.

Lors des essais corrigés, les compteurs d’erreur de l’interface Ethernet du Mac n’ont pas progressé sur les plages sondées. Les relevés du Pi indiquent `throttled=0x0` et une température maximale de 63,7 °C. Le dernier relevé de capture CSI compte 26 images manquantes en NDI et aucune en OMT. Le SDK NDI sur le Mac ne signale aucune image écartée sur les deux voies, mise en régime comprise. Les fenêtres des compteurs de capture, du SDK et de la mesure de décodage diffèrent.

## Comparaison avec la réserve fixe

| Flux | Pauses > 200 ms avant | Avec Metal | Attente médiane avant (ms) | Avec Metal (ms) |
| --- | ---: | ---: | ---: | ---: |
| NDI · Pi 4 | 85 | 3 | 126,98 | 178,76 |
| NDI · PC Intel | 69 | 14 | 142,14 | 181,2 |
| OMT · Pi 4 | 37 | 92 | 143,86 | 325,35 |
| OMT · PC Intel | 113 | 41 | 142,96 | 357,14 |

La référence mesurait la sélection de chaque image séparément en mémoire avec deux images de réserve fixe. Cette série produit deux textures GPU avec une échéance adaptative commune. La charge du Mac et du réseau a varié entre les séances. Les mesures comparent les deux configurations en exploitation. Elles ne permettent pas d’isoler le gain de chaque modification.

## Envoi OMT du PC

Le contrôleur Windows interroge les compteurs Winsock de chaque abonné environ deux fois par seconde. Une expiration, une augmentation des retransmissions ou du temps aller-retour allonge la durée visée pour l’envoi d’une image. Après trois relevés calmes, il la raccourcit. La cible reste entre 16 et 42 ms. Les écritures sont de 8 ou 16 Kio, avec passage à 32 Kio après une écriture lente. Les données de l’image et le profil TCP de Windows sont inchangés. Le Pi conserve le mode direct.

| Mode | Connexion (s) | Octets émis | Octets retransmis | Rapport (%) | Expirations |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16 Kio | 605,59 | 5688669669 | 47149097 | 0,829 | 126 |
| Adaptatif | 605,72 | 5753331512 | 50759960 | 0,882 | 11 |

Les compteurs TCP de la connexion incluent la mise en régime et s’arrêtent au dernier relevé de l’émetteur. Le contrôleur a effectué 1127 sondages valides et 142 changements de durée cible. Le compteur de la file d’émission signale 131 images écartées avant leur envoi. Les images écartées à ce stade et les octets retransmis par TCP sont deux mesures différentes.

## Mise en œuvre

Le décodeur OMT écrit directement en UYVY dans les tampons partagés de Metal. Le récepteur NDI effectue une copie pour restituer l’image au SDK. Chaque voie dispose de neuf tampons. Le GPU convertit simultanément les deux entrées BT.709 à niveaux vidéo en deux textures BGRA de pleine définition. Les tampons ne sont rendus aux décodeurs qu’après l’achèvement de la commande. Le contrôleur commun retient la plus grande demande de réserve des deux voies, entre une et six images. Il ajuste la date de présentation d’au plus un cycle à 60 Hz par image et attend trois secondes avant de réduire la cible.

Sur Mac Apple silicon, compiler le module et vérifier la conversion avec les motifs synthétiques. Les commandes suivantes s’exécutent depuis la racine du dépôt. Utiliser les [émetteurs de test](DUO.md) pendant 640 s, avec `--tcp-mode adaptive` sur Windows en OMT seulement. Lancer chaque commande de réception pendant l’émission correspondante. Le mode Metal se sélectionne sur le lecteur expérimental en ligne de commande. Le réglage « Adaptatif · selon le réseau » dans les sources des régies Mac, iPhone et iPad concerne uniquement le transport OMT d’un client Windows compatible.

```sh
sh mac/build_pair.sh
python3 mac/paired_metal.py
python3 mac/dual_receive.py NDI "$NOM_PI" "$NOM_PC" --peers "$IP_PI" "$IP_PC" --metal --seconds 600 --trace build/metal-ndi.json
python3 mac/dual_receive.py OMT "$IP_PI:6510" "$IP_PC:6510" --metal --seconds 600 --trace build/metal-omt.json
python3 experimental/vulkan/analyze_metal.py build/metal-ndi.json build/metal-omt.json > build/metal.tsv
```

Les traces locales contiennent les temps et les horodatages des sources, sans vidéo. Le relevé publié ne contient que les agrégats. Dans le TSV, les mesures du couple sont répétées sur les lignes des deux sources. Les intervalles qui chevauchent deux minutes sont comptés uniquement dans le bilan global.
