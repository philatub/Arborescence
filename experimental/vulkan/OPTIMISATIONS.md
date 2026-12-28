# Deux caméras 4K15 dans le multiview Metal

Essais du 28 décembre 2026 sur la branche expérimentale Vulkan, à partir de la [série 0.7.0](MULTIVIEW.md). [Relevé de chaque minute et totaux](multiview-optimisations.tsv).

**Le multiview approche 15 images par seconde sur chaque voie.** Sur les trois essais, le Mac a décodé chaque flux à une cadence moyenne comprise entre 14,95 et 15 i/s. Il reste des pauses. La régularité des deux sorties physiques et la latence de projection restent à mesurer.

## Conditions

Le Mac Apple silicon reçoit la caméra CSI IMX477 du Pi 4 en voie A et la webcam USB du PC Intel en voie B. Les deux sources fournissent du 3 840 × 2 160 progressif à 15 i/s. Les stations appliquent le miroir horizontal Vulkan en 4:2:0. Le PC décode le MJPEG de la webcam avec Quick Sync. OMT utilise VMX SQ sur quatre fils par émetteur. Le mode TCP adaptatif concerne uniquement le PC.

Chaque essai dure 600 secondes à partir du moment où chaque vue a soumis au moins quinze images. Le Mac exécute la régie compilée localement avec deux vues Metal. Les stations exécutent des copies isolées du code caméra via `experimental/vulkan/camera_test.py` et leurs bibliothèques installées. L’essai précédent utilisait le pilotage des émissions par les applications installées. La charge du Mac et les conditions du réseau ont aussi varié. Ces essais caractérisent la chaîne complète. Ils ne permettent pas d’attribuer tous les écarts à une modification précise.

## Réception sur le Mac

| Essai | Source | Décodées en i/s | Soumises en i/s | Images soumises | Pauses > 200 ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 · OMT A | Pi 4 | 14,985 | 14,975 | 8 986 | 4 |
| 1 · OMT A | PC Intel | 14,959 | 14,887 | 8 933 | 4 |
| 2 · NDI | Pi 4 | 14,994 | 14,964 | 8 979 | 2 |
| 2 · NDI | PC Intel | 14,987 | 14,837 | 8 903 | 13 |
| 3 · OMT B | Pi 4 | 14,964 | 14,929 | 8 958 | 11 |
| 3 · OMT B | PC Intel | 14,984 | 14,904 | 8 943 | 5 |

Les pauses correspondent aux intervalles de plus de 200 ms entre deux renouvellements de texture. Les images soumises sont comptées au moment de l’envoi à l’affichage Metal. La colonne `both` compte les cycles pendant lesquels les deux textures ont été renouvelées. Le pourcentage s’établit à 99,11 % pour OMT A (8 921 sur 9 001), 98,71 % pour NDI (8 886 sur 9 002) et 98,88 % pour OMT B (8 900 sur 9 001). Les deux lignes de chaque couple partagent ces compteurs. Comparer les totaux de la fenêtre complète. Les durées de chaque minute varient légèrement.

## Décodage VMX sur Apple silicon

Le décodeur répartit les 135 tranches de 16 lignes d’une image UHD en neuf groupes synchronisés par Grand Central Dispatch. Une voie ne remet le tampon à Metal qu’une fois les neuf groupes terminés. Les deux fonctions internes de libvmx dépendent de la révision fixée dans `mac/compile_multiview.sh`. Le test `bash tests/multiview.sh` compare l’intégralité des pixels UYVY à la fonction de référence et reste à exécuter lors d’un changement de révision.

Sur deux voies de mires simultanées, 60 comparaisons par voie ont produit des résultats identiques octet par octet. La durée moyenne par image est passée de 15,22 à 7,65 ms en voie A et de 17,87 à 7,66 ms en voie B. Sur les caméras réelles en OMT B, elle a atteint 2,37 et 2,20 ms respectivement. Aucune image complète n’a été écartée avant VMX sur les deux essais OMT. Les files de présentation ont encore écarté certaines images après décodage.

Dans le relevé, `mean_work_ms` mesure la durée moyenne du décodage VMX en OMT. En NDI, elle couvre uniquement la copie après livraison par le SDK. Ces deux coûts ont des périmètres différents. Le compteur `over_budget` compte les durées de traitement supérieures à 66,67 ms par voie.

## Émission OMT sous Windows

Les deux variantes adaptent la taille des écritures au MSS indiqué par Windows, conservent au maximum deux images en attente par lecteur et temporisent le retour aux petits blocs après une écriture lente. A limite le rattrapage du retard à chaque bloc. B recalcule chaque échéance depuis le début de l’image, conserve un espacement minimal entre blocs et recale l’échéance après un blocage prolongé.

| Dernier relevé TCP de la connexion | A | B |
| --- | ---: | ---: |
| Durée, mise en régime comprise | 602,068 s | 602,336 s |
| Images dont l’envoi dépasse 55 ms | 2 592 | 261 |
| Images écartées à l’émission | 22 | 6 |
| Épisodes d’expiration TCP | 3 | 2 |
| Octets retransmis | 38 070 748 | 48 738 345 |
| Octets sortants | 5 870 340 793 | 5 719 190 306 |
| Proportion retransmise | 0,649 % | 0,852 % |

**Le code conserve B** pour réduire les écritures longues et les pertes dans la file du PC. Sur cette voie, dix images de plus ont été soumises à Metal, avec une pause supplémentaire. La proportion retransmise a augmenté. A obtient le meilleur résultat sur les cycles conjoints. Le réglage du PC ne suffit pas à expliquer les variations sur la voie du Pi. Aucun paramètre TCP global de Windows n’a changé.

## Capture CSI en NDI

Le Pi libère la requête Picamera2 dès la copie vers l’entrée Vulkan. Trois tampons de sortie en mémoire cache permettent de préparer jusqu’à deux images pendant l’encodage NDI. Chaque image conserve le numéro de séquence CSI correspondant. Le dernier relevé indique 8 pertes pour 8 999 images remises à l’émetteur, soit 0,09 % de pertes. La série précédente relevait 232 pertes pour 8 531 images. Les compteurs de la station et la fenêtre du Mac commencent et se terminent à des instants différents.

## Relecture des mesures

Lancer les [commandes du multiview](MULTIVIEW.md#reproduire-les-essais) pendant les émissions. Conserver un journal texte par essai et attendre la ligne `MVRESULT`. Les deux nouvelles colonnes sont vides lors de la lecture des anciens journaux. Le relevé agrégé ne contient ni image, ni adresse réseau, ni nom de machine.

```sh
python3 experimental/vulkan/analyze_multiview.py build/omt-a.log build/ndi.log build/omt-b.log > build/mesures.tsv
```
