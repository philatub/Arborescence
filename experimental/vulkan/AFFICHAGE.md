# Arborescence · Rendu Vulkan plein écran

Première série du 28 décembre 2026 sur la branche expérimentale, avant les [optimisations de réception et d’émission](CAMERA.md). Le réglage **Auto** reste le choix initial. Dans **Réception → Rendu**, choisir **Vulkan** pour demander le plein écran en 1920 × 1080 avec le flux principal. La régie Mac, iPhone ou iPad affiche ce choix lorsque la station annonce le module. Une scène mémorise le moteur demandé. La télémétrie indique le moteur retenu et signale tout repli. La présence des fichiers et du chargeur ne garantit pas la création de la surface sur l’écran choisi.

Le décodeur fournit des images UYVY progressives. Le shader applique une conversion SDR BT.709 en niveaux vidéo. Les entrées 3840 × 2160 sont réduites en 1920 × 1080 par moyenne de blocs de quatre pixels. La cadence HDMI reste celle du bureau. Le test suppose une source NDI conforme à cette colorimétrie. Il ne valide ni le HDR ni l’encodage matériel.

Le décodeur et le rendu partagent une réserve bornée. Le moteur retient la dernière image arrivée à échéance, la copie dans un des deux tampons d’entrée et attend la disponibilité de ce tampon avant de le réutiliser. La sortie du calcul est copiée vers la surface Vulkan sans relecture par le processeur. La file FIFO laisse le système de présentation cadencer les sorties. La synchronisation entre projecteurs reste à mesurer sur les sorties physiques.

## Réception simultanée de la même mire sur deux postes

Mire numérotée émise depuis le Mac. Une voie par station, chaque protocole et format à tour de rôle. Réserve d’une image, dix premières soumissions au moins avant mesure, environ huit secondes par ligne. Le PC Intel Gen11 dispose d’un écran 1080p60. Le Pi 4 utilise le compositeur Wayland sur une sortie virtuelle NOOP-1. Ses deux ports HDMI sont déconnectés. Les voies 1 et 2 ont été exercées séparément.

| Entrée | PC Intel, images soumises et i/s | Pi 4, images soumises et i/s |
| --- | ---: | ---: |
| OMT 1080p30 | 234 · 29,25 | 239 · 29,87 |
| NDI 1080p30 | 238 · 29,75 | 238 · 29,74 |
| OMT 1080p60 | 476 · 59,50 | 475 · 59,37 |
| NDI 1080p60 | 473 · 59,12 | 479 · 59,87 |
| OMT 2160p15 | 120 · 15,00 | 119 · 14,87 |
| NDI 2160p15 | 120 · 15,00 | 119 · 14,87 |

Le compteur Vulkan incrémente après acceptation de la soumission par le système de présentation. Aucun rejet interne n’a été compté sur ces fenêtres. Des pertes en amont et des différences à l’écran restent possibles. Ces essais courts ne mesurent ni la latence caméra-écran, ni le déchirement, ni la tenue de deux projecteurs simultanés. Le Pi a renvoyé `throttled=0x0` au contrôle final.

## Comparaison sur le PC seul

Mesures successives de douze secondes en 1080p60 sur la voie 2, avec la même réserve et le même type de mire. Chaque moteur utilise son propre compteur de soumissions. Les images écartées incluent les décisions de la file de lecture et les refus du moteur.

| Protocole | Moteur | Soumises | i/s | Écartées | Attente interne P95 |
| --- | --- | ---: | ---: | ---: | ---: |
| OMT | Direct3D 11 | 601 | 50,08 | 106 | 23,87 ms |
| OMT | Vulkan | 714 | 59,50 | 0 | 22,03 ms |
| NDI | Direct3D 11 | 610 | 50,83 | 105 | 19,95 ms |
| NDI | Vulkan | 701 | 58,41 | 0 | 21,09 ms |

Le P95 porte sur les 180 derniers échantillons de la file du moteur. Il varie peu ici. Le gain constaté concerne la cadence. Un essai préliminaire de huit secondes sur la voie 1 avec Direct3D 11 avait donné 51,12 i/s en OMT et 17,50 i/s en NDI. La chute NDI n’a pas été reproduite lors de la comparaison. Il faudra répéter les mesures sur des séquences longues et des contenus complexes avant de changer le moteur par défaut.

Avec les paramètres NDI initiaux, le PC ne recevait aucune image, y compris hors écran. Le banc a obtenu des images en ciblant la découverte sur le Mac, en utilisant le point de connexion annoncé pour la source exacte et en demandant le TCP natif pour le seul émetteur de mire. Le Pi a utilisé la découverte ordinaire avec le même émetteur. Le protocole effectif sur le câble reste à confirmer. Les essais n’isolent pas une cause unique. Les profils TCP système et les pare-feu restent inchangés.

Le retrait simulé du shader a provoqué le repli attendu en OMT 1080p30. Le PC a repris en Direct3D 11 et le Pi en Qt sur la sortie virtuelle. Le repli DMA-BUF reste à vérifier avec un écran HDMI.

## Reproduire sur des copies de test

Utiliser des copies séparées des clients 0.6.0 inactifs et les prérequis du [banc hors écran](README.md). À la racine du client Pi, ou dans `runtime` sous Windows, placer `pi_app.py`, `pi_station.py`, `ndi_media.py`, `pi_media.py`, `vulkan_camera.py`, `vulkan_display.py`. Sous Windows, actualiser aussi `win_media.py`. Conserver sous `experimental/vulkan` le fichier `screen.py`, les shaders `convert.spv` et `camera.spv` et la bibliothèque `convert.so` ou `convert.dll`. Sur Pi, compiler aussi la nouvelle surface Wayland avec `bash pi/build-wayland.sh`. Le pilote Vulkan système est requis.

Pour préparer les archives depuis le dépôt, compiler les deux cibles avec `build.sh` dans le dossier du banc, puis réunir les deux bibliothèques ARM64 `convert.so` et `wayland.so` dans un dossier. Utiliser le paquet Windows x64 0.6.0 du même dépôt.

```sh
python3 experimental/vulkan/package.py --arm "$ARM_DIR"
```

Le ZIP Windows contient la station complète. Le TAR du Pi complète une copie de la station. Les deux sont créés sous `build/vk/live`. Arrêter le client habituel avant de lancer une copie utilisant la même identité de station. La régie de test Mac ne contient aucune mise à jour automatique du Pi.

Sur le Mac, lancer une seule mire à la fois. NDI annonce la mire sur le réseau local. Le paramètre de transport temporaire est propre au processus.

```sh
python3 experimental/vulkan/source.py OMT --ip "$MAC_IP" --peer "$PI_IP" --peer "$PC_IP" --height 1080 --fps 60 --seconds 45
python3 experimental/vulkan/source.py NDI --name ArboVulkan --ndi-tcp --height 1080 --fps 60 --seconds 45
```

Dans la session graphique du client de test, adapter le nom exact de l’écran. Sous Windows, utiliser le Python de la station, dans `runtime`.

```sh
python3 experimental/vulkan/screen.py OMT "$MAC_IP:16651" --display "$DISPLAY_NAME" --lane 2 --seconds 12
python3 experimental/vulkan/screen.py NDI ArboVulkan --sender "$MAC_IP" --display "$DISPLAY_NAME" --lane 2 --seconds 12
```

L’option `--sender` cible une adresse privée. Dans le client, la variable facultative `ARBO_NDI_PEER` cible la recherche pendant la découverte. Seule une adresse unique correspondant au poste est conservée pendant quinze secondes. Sans indication, le SDK recherche par nom. Ajouter `--auto` pour la référence ou `--fallback` pour simuler un shader absent. Le banc accepte une sortie virtuelle explicitement nommée. La régie habituelle conserve son filtrage des écrans.
