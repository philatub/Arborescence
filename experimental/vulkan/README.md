# Réception vidéo et calcul Vulkan hors écran

Pour le moteur intégré aux clients et à la régie, voir [Rendu plein écran](AFFICHAGE.md) puis [Caméras et réception optimisée](CAMERA.md).

[Optimisations TCP, VMX et CSI · trois essais de dix minutes](OPTIMISATIONS.md) · [Détail par minute](multiview-optimisations.tsv)

[Multiview intégré à la régie Mac 0.7.0](MULTIVIEW.md) · [Relevé des deux voies](multiview.tsv)

[Double réception Metal, synchronisation commune et TCP adaptatif](METAL.md) · [Détail par minute](metal.tsv)

[Deux caméras 4K15 sur Mac pendant dix minutes par protocole](DUO.md) · [Détail par minute](duo.tsv)

Ce banc d’essai indépendant s’appuie sur les récepteurs OMT et NDI d’Arborescence 0.6.0. Il vérifie le coût d’une transformation d’image par station. [Résultats sur Pi 4 et PC Intel](MESURES.md).

Le chemin de production reste inchangé. Le Pi utilise Wayland et DMA-BUF, le PC utilise Direct3D 11. Le banc ne sollicite ni caméra, ni fenêtre, ni écran. La mire est visible sur le réseau pendant les mesures. OMT limite les abonnés aux adresses indiquées. La découverte NDI annonce la mire sur le LAN.

## Conception

La [préversion Shotcut 27.1](https://github.com/mltframework/shotcut/releases/tag/v26.12.26) a motivé l’étude de trois mécanismes.

- [Shotcut, sélection de l’image prête](https://github.com/mltframework/shotcut/blob/049a1da72e6d52ac886989d392c6f82fefc6a0d5/src/vulkanpreviewrenderer.cpp#L239-L324). La prévisualisation peut retenir l’image disponible la plus récente. Ici, on compte chaque image terminée pour détecter les ruptures de cadence.
- [MLT, partage des textures et sémaphores](https://github.com/mltframework/mlt/blob/612948bcf6940d19a4a9fcdc9de7c553cb87f9f1/src/modules/placebo/display_export.c#L50-L60). Notre prototype utilise deux paires de tampons et une barrière de mémoire avec une clôture Vulkan par paire. La paire reste réservée jusqu’à la fin du calcul.
- [libplacebo, synchronisation mémoire](https://code.videolan.org/videolan/libplacebo/-/blob/aaafef9d3f42daadb89511a04a83f6355443abae/src/vulkan/gpu_buf.c). Le prototype impose une mémoire visible et cohérente pour le CPU. Il refuse les périphériques Vulkan purement logiciels.

Le code de calcul est propre à Arborescence, en C11 et GLSL, sans dépendance de compilation envers ces trois projets. Ce test isole Vulkan. Il ne mesure pas le moteur de Shotcut, ses filtres HDR ou sa précision flottante.

La source Mac génère une mire SDR BT.709 numérotée. Le décodeur VMX écrit directement dans le tampon UYVY. Pour NDI, une copie libère la trame du SDK à la fin du rappel. Une invocation traite deux pixels de sortie. L’entrée 3840 × 2160 est réduite par moyenne de blocs de 2 × 2 pixels. La sortie BGRA8 mesure toujours 1920 × 1080. Les coefficients entiers supposent des niveaux vidéo limités. Le test ne modifie aucun codec et n’active ni Quick Sync ni Vulkan Video.

| Mode | Travail mesuré |
| --- | --- |
| `raw` | Réception et décodage UYVY, sans conversion |
| `cpu` | Même entrée puis conversion par la fonction de référence C, un thread et optimisation -O3 |
| `vk` | Conversion Vulkan avec attente de chaque image |
| `overlap` | Deux paires de tampons, soumission sur le fil de réception et attente sur un second fil |

Le test initial utilise deux entrées aléatoires et vérifie tous les octets de chaque sortie contre la fonction C. Une non-concordance interrompt le test. En direct, la lecture du compteur est faite en UYVY avant conversion. Le banc attend la fin de chaque calcul sans recopier l’image de sortie vers un autre tampon.

## Reproduction

Utiliser des dossiers temporaires réservés au test et des stations inactives. Les deux machines doivent disposer des récepteurs Arborescence et des bibliothèques correspondant aux protocoles testés. Les chemins ci-dessous supposent une installation dans le dossier utilisateur. La préparation se fait hors des répertoires de production.

Sur Linux ARM64, placer `build.sh`, `convert.c`, `present.h`, `convert.comp`, `camera.comp` et `bench.py` dans le même répertoire. Prévoir un compilateur C, les en-têtes Vulkan, le chargeur Vulkan système et glslangValidator. Exécuter dans ce répertoire les commandes suivantes.

```sh
sh build.sh linux
export PYTHONPATH="$HOME/Arborescence"
python3 bench.py
python3 bench.py --height 2160
```

Le shader SPIR-V issu de cette compilation est commun aux deux plateformes. Sur le Mac, utiliser un environnement Python isolé avec ziglang 0.14.1 et les en-têtes Vulkan. Donner des chemins absolus pour les variables.

```sh
PYTHON="$VIRTUAL_ENV/bin/python" VULKAN_HEADERS="$HOME/vulkan/include" sh experimental/vulkan/build.sh windows
python3 -m unittest discover -s experimental/vulkan
```

Dans le dossier de test Windows, placer `convert.dll`, `convert.spv` et `bench.py`. Depuis le dossier utilisateur, vérifier les deux formats.

```powershell
.\Arborescence\runtime\python.exe .\arbo-vk\bench.py
.\Arborescence\runtime\python.exe .\arbo-vk\bench.py --height 2160
```

Pour piloter la mesure du Mac, utiliser deux alias SSH de maintenance déjà configurés, avec clés d’hôte vérifiées. La clé restreinte de la régie ne permet pas de lancer du code de test. Utiliser le même nom de dossier sur les deux postes, sous /tmp sur le Pi et sous le dossier utilisateur sur Windows. Par défaut, ce nom est `arbo-vk`. La passerelle Mac doit être compilée. Remplacer les variables d’environnement et les alias par les valeurs du banc.

```sh
python3 experimental/vulkan/latency.py OMT --ip "$MAC_IP" \
  --station "pi,pi-test,$PI_IP" --station "pc,pc-test,$PC_IP" \
  --height 1080 --fps 30 --seconds 10 --modes raw cpu vk overlap
```

Remplacer OMT par NDI et tester les couples 1080/30, 1080/60 et 2160/15. L’option `--detail` ajoute une texture animée à forte complexité. Un seul argument `--station` permet d’isoler un poste. Le script ne transfère aucun binaire et n’écrit aucun réglage distant.

Pour les essais manuels sans échange d’horloge, utiliser `source.py` sur le Mac et `bench.py` sur chaque poste avec les mêmes paramètres de définition et de cadence. Le récepteur attend `--protocol OMT --source "$MAC_IP:16651"` ou `--protocol NDI --source ArboVulkan`. La source est bornée en durée. Pour chaque séquence, prévoir deux secondes de mise en régime par mode et le délai de découverte réseau. Le mode à deux tampons doit terminer la série.
