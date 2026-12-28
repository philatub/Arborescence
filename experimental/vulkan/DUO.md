# Deux caméras UHD à 15 i/s en réception sur Mac

Essais du 28 décembre 2026 sur la branche expérimentale Vulkan. Le [relevé par minute](duo.tsv) contient les compteurs du récepteur, sans adresse réseau, horodatage absolu ni image.

## Conditions

Le Pi 4 capture en CSI avec un IMX477. Le PC Intel décode le MJPEG de la webcam USB avec Quick Sync. Les deux stations appliquent le miroir Vulkan en parallèle de l’encodage, suivant le [protocole caméra](CAMERA.md). Chaque essai transmet deux flux de même protocole en 3 840 × 2 160 progressif SDR. Le Mac reçoit les deux flux sur son interface Ethernet. L’essai NDI précède l’essai OMT SQ. Sur le PC, le mode OMT `balanced` espace les écritures TCP de 16 Kio. Sur le Pi, l’envoi OMT est direct. Ces réglages restent propres au banc.

Un premier essai NDI sans réserve s’est interrompu après sept minutes. Les deux réceptions sont tombées sous 2,3 i/s sur la septième minute. La charge du Mac sur une minute atteignait 191 juste après l’arrêt. Cette tentative ne figure pas dans les totaux. Les deux essais complets ci-dessous incluent tous leurs ralentissements. D’autres travaux, dont une compilation Xcode, ont sollicité le Mac pendant les essais. Les conditions de charge ont varié. Les écarts mesurés entre sessions ne permettent donc pas d’isoler l’effet du protocole.

## Décodage

Chaque voie dispose de son propre fil de réception. Après la première image des deux voies, le banc laisse passer cinq secondes. Il compte ensuite les images décodées pendant les mêmes 600 s sur l’horloge monotone du Mac, soit 9 000 images attendues par source. La cadence est le nombre d’images divisé par 600. Les P95, P99 et maxima portent sur les intervalles entre deux images décodées. La cible est de 66,67 ms. Le bilan global inclut les intervalles à cheval sur deux minutes, que les lignes individuelles du TSV excluent.

| Flux | Images | i/s | P95 (ms) | P99 (ms) | Maximum (ms) | > 200 ms | > 400 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NDI · Pi 4 | 8684 | 14,4733 | 99,76 | 224,13 | 549,57 | 115 | 5 |
| NDI · PC Intel | 8670 | 14,45 | 113,48 | 214,35 | 495,36 | 111 | 8 |
| OMT · Pi 4 | 8879 | 14,7983 | 94,87 | 180,02 | 525,12 | 68 | 3 |
| OMT · PC Intel | 8684 | 14,4733 | 105,11 | 337,53 | 993,67 | 150 | 30 |

## Restitution logicielle

Chaque voie possède cinq tampons UYVY, dont deux images de réserve nominale. L’horloge logicielle de 60 Hz est commune. Les échéances de chaque caméra restent indépendantes. Le lecteur garde l’image précédente si la suivante manque, et choisit la plus récente lorsque plusieurs images sont prêtes. Une image remplacée avait une échéance déjà atteinte. Un débordement libère l’image en attente la plus ancienne. Les compteurs portent sur les événements de la fenêtre. Une image reçue pendant la mise en régime peut donc être présentée dans cette fenêtre, et inversement à la fin.

| Flux | Mises à jour | Attente médiane (ms) | P95 d’attente (ms) | > 200 ms | Maximum entre mises à jour (ms) | Remplacées | Débordements |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NDI · Pi 4 | 8644 | 126,98 | 169,94 | 85 | 549,76 | 17 | 24 |
| NDI · PC Intel | 8654 | 142,14 | 170,86 | 69 | 563,18 | 4 | 11 |
| OMT · Pi 4 | 8850 | 143,86 | 171,9 | 37 | 528,82 | 9 | 21 |
| OMT · PC Intel | 8618 | 142,96 | 173,19 | 113 | 999,79 | 9 | 57 |

L’attente commence quand le tampon est prêt. L’essai mesure les décisions de présentation en mémoire. Aucun écran physique, lecteur tiers, rendu de fenêtre ou asservissement des horloges des caméras n’intervient. La latence optique et le déchirement d’image restent à vérifier sur écran.

## Lecture des ralentissements

- En NDI, 87 paires de pauses supérieures à 200 ms ont au moins 100 ms en commun sur les deux voies. Les minutes 2 et 8 concentrent 162 des 226 intervalles de plus de 200 ms. Le SDK signale 283 images écartées sur la voie du Pi et 6 sur celle du PC, mise en régime incluse. Le dernier relevé de l’émetteur CSI signale 36 images manquantes selon la séquence CSI sur 9 032 images traitées. Ces compteurs ne couvrent pas les mêmes fenêtres et ne doivent pas être additionnés.
- En OMT, 45 paires de pauses répondent au même critère. Sur la voie du PC, 122 des 150 intervalles de plus de 200 ms comportent une lecture de la charge utile de plus de 100 ms. Le temps de lecture maximal atteint 977,67 ms. Sur la voie du Pi, 35 des 68 intervalles répondent à ce critère. Le décodage VMX se termine en moyenne en 15,56 ms pour le Pi et en 13,28 ms pour le PC. Les maxima atteignent respectivement 442,33 et 412,23 ms. Ces temps écoulés incluent les périodes où le système suspend le fil de travail.
- Windows signale 47 149 097 octets retransmis et 126 expirations TCP en 605,59 s de connexion OMT, dont 123 sur les 300 premières secondes. Les fenêtres de connexion et de décodage sont légèrement décalées. Les cinq dernières minutes donnent 15,003 i/s sur le Pi et 14,987 i/s sur le PC. Le dernier relevé du Pi compte 9 053 images OMT traitées sans saut CSI. Le déficit de capture estimé sur la webcam est nul à la fin de la connexion. Il ne s’agit pas d’un compteur de séquence USB.
- Les sondages du Pi pendant les deux essais indiquent `throttled=0x0`, avec 62,3 °C au maximum relevé. Les compteurs d’erreur d’interface du Mac n’ont pas progressé sur les plages sondées. Les retransmissions observées sur Windows justifient un nouvel essai du transport OMT avec charge maîtrisée. Elles ne localisent pas à elles seules l’origine des ralentissements.
- La relecture simulée en mode adaptatif donne 135 intervalles de plus de 200 ms pour les deux voies NDI réunies et 81 pour les deux voies OMT. Sur la même horloge idéale, une réserve de deux images donne respectivement 147 et 140. En adaptatif, l’attente médiane simulée de la webcam monte à 198 ms en NDI et 211 ms en OMT. Le choix dépend du délai acceptable en régie.

## Coût sur le Mac

Le mode direct fournit l’adresse UYVY au consommateur jusqu’au retour du rappel. VMX écrit dans une surface réutilisée par voie. NDI prête sa surface. Lorsque la réserve est active, VMX décode directement dans le tampon réservé. NDI effectue une copie pour libérer immédiatement l’image du SDK. Le passage de quatre à deux octets par pixel divise par deux la taille utile d’une image décodée, de 33 177 600 à 16 588 800 octets. Le débit comprimé sur le réseau reste déterminé par les émetteurs.

Le récepteur complet, avec deux images de réserve, utilise en moyenne 87,16 % d’un cœur en NDI et 66,27 % en OMT. Le maximum de mémoire résidente observé toutes les cinq secondes atteint respectivement 336 et 314 Mio. Ces valeurs couvrent les deux voies du processus Mac.

Les contrôles suivants sont distincts des essais de dix minutes. Chaque ligne représente une nouvelle capture simultanée. Le format BGRX et le format UYVY sont comparés en remise immédiate. Les réglages des sources sont conservés par protocole. Les variations de charge du Mac limitent la portée des écarts de temps processeur. Rapporté au nombre d’images effectivement décodées par les deux voies, le temps processeur passe de 26,73 à 16,44 ms par image en OMT et de 33,38 à 27,30 ms en NDI. La séquence UYVY NDI livre moins d’images que la séquence BGRX. On ne peut donc pas conclure à un gain de cadence NDI. Les deux vérifications courtes du mode adaptatif attestent son fonctionnement en direct.

| Protocole | Sortie | Durée (s) | CPU (% d’un cœur) | Pi (i/s décodées) | PC (i/s décodées) |
| --- | --- | ---: | ---: | ---: | ---: |
| NDI | BGRX direct | 25 | 100,41 | 15,0 | 15,08 |
| NDI | UYVY direct | 25 | 77,21 | 14,04 | 14,24 |
| OMT | UYVY direct | 25 | 49,32 | 15,0 | 15,0 |
| OMT | BGRX direct | 25 | 79,97 | 15,0 | 14,92 |
| NDI | UYVY adaptatif | 30 | 90,26 | 14,9667 | 14,9667 |
| OMT | UYVY adaptatif | 30 | 58,12 | 15,0 | 15,0 |

Durant les 30 s de contrôle adaptatif par protocole, aucun intervalle entre deux mises à jour logicielles ne dépasse 100 ms et aucun tampon ne déborde. L’attente médiane sur la voie du Pi atteint 144 ms en NDI et 138 ms en OMT. Sur la voie du PC, elle atteint respectivement 243 et 225 ms. Ces essais courts ne valident pas la tenue du mode adaptatif pendant dix minutes. Une réserve variable par voie peut également décaler les deux sources entre elles.

## Reproduire

Sur deux stations au repos, utiliser les [commandes caméra](CAMERA.md) avec le mode `mirror`, la hauteur 2160 et une durée de 640 s pour couvrir la découverte et la mise en régime. Pour l’essai OMT, ajouter `--tcp-mode balanced` sur Windows uniquement. Les émetteurs de test s’arrêtent au départ du lecteur ou à l’expiration de la durée. Prévoir sur le Mac la bibliothèque VMX du projet et le runtime NDI. Depuis la racine du dépôt, lancer le lecteur correspondant aux deux sources actives. Les deux noms NDI sont les libellés de caméra sans le nom de la station. Sans `--peers`, utiliser les noms NDI complets.

```sh
python3 mac/dual_receive.py NDI "$NOM_PI" "$NOM_PC" --peers "$IP_PI" "$IP_PC" \
    --reserve 2 --seconds 600 --trace build/duo-ndi.json
python3 mac/dual_receive.py OMT "$IP_PI:6510" "$IP_PC:6510" \
    --reserve 2 --seconds 600 --trace build/duo-omt.json
python3 experimental/vulkan/analyze_pair.py build/duo-ndi.json
python3 experimental/vulkan/analyze_pair.py build/duo-omt.json
```

Sans `--reserve`, le lecteur livre les images immédiatement. L’option `--rgb` sélectionne la référence BGRX sans réserve. La valeur 0 conserve l’horloge commune sans réserve, 1, 2 et 4 fixent le nombre d’images, 6 active le mode adaptatif. Le fichier local facultatif `--trace` contient uniquement les instants relatifs de décodage, les horodatages des sources et les temps de lecture et de décodage OMT. Utiliser un nouveau nom à chaque essai. La relecture simule les cinq réglages sur une horloge idéale de 60 Hz, sans coût de copie ni retard de planification. Elle sert à comparer les réglages sur les mêmes arrivées. Les tableaux de ce document proviennent du traitement en direct.
