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

Sur le même Mac, le récepteur indépendant libomt v1.0.0.19 a décodé et vérifié 120 images consécutives du banc privé. Le test OSC a contrôlé les pixels après sélection de la mire, passage au noir, retour au fichier et reconnexion. Le fichier objet du module KMS a été compilé pour Linux ARM64 avec les en-têtes libdrm 2.4.114. L’édition de liens a ensuite été vérifiée sur le Pi 4. Le test physique HDMI reste à faire. Les huit sorties simultanées restent à tester.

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

## Raspberry Pi 4 sous Trixie 64 bits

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
