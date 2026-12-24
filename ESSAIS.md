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

Sur le même Mac, le récepteur indépendant libomt v1.0.0.19 a décodé et vérifié 120 images consécutives du banc privé. Le test OSC a contrôlé les pixels après sélection de la mire, passage au noir, retour au fichier et reconnexion. Le fichier objet du module KMS a été compilé pour Linux ARM64 avec les en-têtes libdrm 2.4.114. Reste à réaliser l’édition de liens et l’essai sur carte. Aucun résultat de performance sur Pi ou sur huit sorties à ce stade.

## Synchronisation

La passerelle attribue une date commune aux créneaux de 1/60 s à partir de l’heure Unix. Les horodatages OMT utilisent des unités de 100 ns calculées par division entière depuis le numéro absolu. Le récepteur attend par défaut quatre images, soit 66,67 ms avant la demande de présentation. Cette réserve réglable par `--delay` absorbe une partie des fluctuations. La latence totale inclut aussi l’âge de la texture, le prochain rafraîchissement et le traitement du projecteur.

Sur un Pi en double sortie, les deux images doivent porter le même numéro. En cas de retard sur une voie, la paire précédente reste affichée. Les images périmées sont éliminées. Le module KMS écrit les tampons arrière puis demande une bascule atomique des deux plans primaires à la verticale, sans option asynchrone. Les deux sorties gardent leurs propres instants de rafraîchissement. Les compteurs de balayage sont observés après chaque bascule. Le programme tente de restituer les plans initiaux à l’arrêt normal, par Ctrl-C ou SIGTERM.

Entre plusieurs Pi, la date cible est commune mais chaque Pi décide localement de maintenir sa dernière paire. Il n’y a pas de verrouillage matériel des balayages (genlock), de décision de maintien partagée entre boîtiers ni de garantie sur la phase optique. Les textures Syphon entrantes peuvent aussi avoir été produites à des instants différents. Pour un panoramique raccordé, préférer des vues issues du même rendu et mesurer les écarts aux raccords.

## Sur le Pi 4 disponible

1. Relier le Mac et le Pi en Ethernet sur un réseau de test. Vérifier 1 000 Mbit/s sur le Pi, l’alimentation et le refroidissement, la mémoire et le système 64 bits. Relever `bash pi/diagnostic.sh` avant et après. Configurer une horloge commune, contrôler l’écart réel avec la référence et viser moins de 1 ms. Le rejet logiciel au-delà d’une seconde sert uniquement à repérer une grosse erreur.
2. Suivre le [démarrage rapide](README.md#essai-ethernet). Commencer avec un seul canal, puis deux, sans HDMI. Tester `--threads 1` et `--threads 2` pour deux voies simultanées. Relever le débit, la charge des quatre cœurs, la température, le bridage éventuel et les pertes. La capacité de décodage H.264 ou HEVC ne préjuge pas du débit VMX logiciel.
3. En console, arrêter les autres lecteurs et vérifier les modes actifs avec `modetest -M vc4 -p`. Identifier le contrôleur KMS grâce aux chemins `/sys/class/drm/card*-HDMI-A-*/status`. Avec un écran, activer un seul HDMI. Avec deux, vérifier deux contrôleurs de balayage distincts. Le module exige 1 920 × 1 080 progressif à 60 Hz exacts sur chaque sortie, déjà actifs. Il refuse le 59,94 Hz, le clonage sur un seul contrôleur et les conflits d’accès. Voir la [documentation Raspberry Pi](https://www.raspberrypi.com/documentation/computers/configuration.html) pour les modes HDMI.
4. Compiler puis essayer chaque configuration séparément. Adapter `card1` au diagnostic. Le programme prend temporairement les sorties de la console. Lancer depuis SSH pour garder le contrôle et éviter de masquer les résultats.

```sh
bash pi/build-kms.sh
python3 receiver.py 192.0.2.10 1 --check --seconds 60 --kms /dev/dri/card1
# Après raccordement et activation des deux écrans
python3 receiver.py 192.0.2.10 1 2 --check --seconds 60 --kms /dev/dri/card1
```

5. Passer à 30 minutes puis deux heures seulement après les essais courts. Viser 108 000 puis 432 000 groupes, zéro `holds` (paire manquante), `gaps` (trou de numérotation), `wrong_code` (mauvais pixels), `queue_full` et `vblank_skips` (intervalles sans bascule observés). Les commandes retournent 1 en cas d’anomalie surveillée. Surveiller aussi `late`, `max_wake_ms`, la dérive de l’horloge et la température. Comparer à une scène de spectacle représentative sans `--check`. Un arrêt réseau prolongé met fin à l’essai. Rétablir la liaison puis relancer.
6. Filmer ensemble les deux images, si possible à 240 i/s avec une exposition courte. Comparer les compteurs en début, milieu et fin. En bas de la mire, quatre cases codent le canal, seize le numéro modulo 65 536, bit fort à gauche, blanc = 1. Une rupture horizontale du mouvement dans une image suggère une déchirure (tearing). Confirmer sur plusieurs prises en tenant compte du balayage de la caméra. Un double contour au raccord invite à comparer les numéros. Une traînée visible aussi sur un seul projecteur invite à vérifier l’exposition, le traitement de mouvement et la rémanence. Désactiver l’interpolation sur les appareils de test. Pour mesurer la latence absolue, cadrer également une référence locale du même numéro et tenir compte de son propre délai.

## Décision de dimensionnement

Le [lecteur officiel](https://github.com/openmediatransport/omtplayer/blob/38d2947e051ee5f38282b65f95836cb1e9a6d127/Program.cs) utilise le premier connecteur actif. Le double affichage nécessite le récepteur expérimental. Si un Pi 4 tient deux voies avec marge et sans défaut optique, tester ensuite la synchronisation entre deux boîtiers avant d’envisager quatre décodeurs doubles. Sinon, caractériser le Pi 4 en simple sortie puis le Pi 5. Ne pas engager huit achats sur un essai Mac.

Pour la distribution seule, l’hypothèse de travail exclut Mac et projecteurs. Une réserve de 400 € pour le commutateur, sa liaison 10 Gb/s et le câblage commun laisse strictement moins de 200 € par nœud simple ou 400 € par nœud double, alimentation, refroidissement, boîtier, stockage et liaisons locales compris. Il s’agit de plafonds de conception. Pour huit flux semblables à la mire mesurée, 4 × 416,81 = 1 667,24 Mbit/s utiles en moyenne. Vérifier les pointes des scènes réelles, les huit encodages simultanés et les files du commutateur sur le Mac retenu. Le choix du Mac et toute commande de matériel restent ouverts.
