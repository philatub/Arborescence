# Banc Vulkan du 28 décembre 2026

**Décision de développement**. Garder le module isolé. Sur Intel, essayer ensuite un rendu direct de la texture avec une correction colorimétrique. Sur le Pi 4, conserver la sortie DMA-BUF actuelle pour une image sans effet. Réserver le calcul Vulkan aux traitements justifiant son coût. La décision sur deux sorties indépendantes exige une mesure avec deux écrans.

## Conditions des essais

Base Arborescence 0.6.0, révision `81f3cf7`. Un Mac émet une mire animée avec compteur vers deux postes en même temps. Le Pi 4 utilise le GPU V3D 4.2.14.0, pilote Mesa V3DV 26.2.8 et Vulkan 1.3.354. Le PC utilise Intel Gen11, pilote Windows 27.20.100.9168 et Vulkan 1.2.162. Chaque station a négocié 1 Gbit/s. Une seule réception par station. Aucune autre voie active dans Arborescence. Le shader est le même sur les deux plateformes.

La mesure porte sur le décodage suivi du calcul hors écran. Le résultat est une image BGRA8 1080p, même pour l’entrée UHD. Les tests de conformité ont comparé deux sorties complètes par format et par appareil, soit 4 147 200 pixels par contrôle. Toutes les comparaisons CPU et Vulkan étaient identiques. Ce contrôle vérifie la concordance des deux implémentations de la conversion définie ici. La calibration physique reste à faire.

## Cadence sur mire à barres mobiles

Pour chaque protocole et format, les quatre modes s’enchaînent dans l’ordre des colonnes. Deux secondes de mise en régime précèdent chaque mesure de sept secondes. Les valeurs sont des images terminées par seconde. Une variation autour de la cadence nominale est possible sur ces fenêtres courtes. La dernière colonne indique les numéros manquants entre les images terminées dans le mode à deux tampons.

| Poste | Flux | Entrée | Décodage seul | CPU | Vulkan série | Vulkan en parallèle | Manquantes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pi 4 | OMT | 1080p30 | 30,044 | 30,054 | 29,974 | 30,032 | 0 |
| Pi 4 | NDI | 1080p30 | 29,998 | 30,005 | 30,001 | 29,99 | 0 |
| Pi 4 | OMT | 1080p60 | 59,668 | 58,544 | 53,911 | 59,748 | 2 |
| Pi 4 | NDI | 1080p60 | 59,889 | 58,666 | 57,686 | 59,861 | 1 |
| Pi 4 | OMT | 2160p15 | 15,008 | 15,006 | 15,01 | 15,065 | 0 |
| Pi 4 | NDI | 2160p15 | 14,995 | 14,979 | 14,988 | 15,011 | 0 |
| Intel | OMT | 1080p30 | 30,033 | 30,008 | 30,008 | 29,956 | 0 |
| Intel | NDI | 1080p30 | 30,015 | 29,999 | 29,897 | 29,898 | 1 |
| Intel | OMT | 1080p60 | 59,498 | 58,505 | 58,764 | 59,684 | 2 |
| Intel | NDI | 1080p60 | 58,812 | 57,999 | 59,736 | 59,72 | 2 |
| Intel | OMT | 2160p15 | 15,012 | 15,018 | 15,041 | 15,028 | 0 |
| Intel | NDI | 2160p15 | 15,005 | 14,939 | 14,821 | 14,936 | 0 |

Les ruptures du compteur intègrent aussi celles de la source. À 60 i/s, le Mac a sauté 44 numéros en OMT et 34 en NDI sur les séquences complètes, mises en régime comprises. Les fenêtres des deux récepteurs sont indépendantes. Les écarts ne peuvent pas tous être attribués à la réception. Aucun doublon ni retour arrière détecté sur les 48 fenêtres de la série à barres.

## Coût du traitement sur la même série

La charge CPU est celle du processus de réception complet, avec 100 % pour un cœur. Les temps sont les médianes de conversion en millisecondes après disponibilité de l’UYVY. Le temps Vulkan inclut la soumission et l’attente de fin du traitement. Le temps GPU est mesuré entre deux horodatages de la file Vulkan. La dernière colonne représente la somme de ces durées rapportée à la fenêtre. Elle exclut les autres usages du GPU. Le test CPU emploie la référence C du banc. Les rendus Direct3D 11 et Wayland de la version stable ne sont pas évalués dans cette comparaison.

| Poste | Flux | Entrée | CPU réf. (%) | CPU avec Vulkan (%) | Réf. (ms) | Vulkan parallèle (ms) | GPU (ms) | Temps GPU (%) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Pi 4 | OMT | 1080p30 | 55,3 | 33,9 | 10,415 | 13,575 | 13,174 | 39,54 |
| Pi 4 | NDI | 1080p30 | 53,1 | 38,8 | 7,037 | 13,515 | 13,126 | 39,5 |
| Pi 4 | OMT | 1080p60 | 88,4 | 56,2 | 7,112 | 13,113 | 12,74 | 76,6 |
| Pi 4 | NDI | 1080p60 | 104,1 | 75,7 | 7,115 | 13,585 | 13,157 | 79,27 |
| Pi 4 | OMT | 2160p15 | 79,5 | 48,9 | 16,535 | 18,901 | 18,619 | 28,74 |
| Pi 4 | NDI | 2160p15 | 79,2 | 69,3 | 9,902 | 20,27 | 19,936 | 30,49 |
| Intel | OMT | 1080p30 | 39,3 | 16,0 | 7,856 | 3,227 | 2,438 | 7,33 |
| Intel | NDI | 1080p30 | 36,6 | 14,7 | 8,678 | 3,224 | 2,448 | 7,35 |
| Intel | OMT | 1080p60 | 51,9 | 27,4 | 5,86 | 3,161 | 2,444 | 14,71 |
| Intel | NDI | 1080p60 | 49,8 | 31,8 | 5,879 | 3,24 | 2,455 | 14,69 |
| Intel | OMT | 2160p15 | 42,5 | 28,1 | 9,976 | 4,982 | 4,381 | 6,59 |
| Intel | NDI | 2160p15 | 47,1 | 38,5 | 9,883 | 5,102 | 4,432 | 6,64 |

Sur le Pi à 60 i/s, la conversion seule mobilise plus des trois quarts du temps de la file GPU. Le chevauchement avec le décodage permet de se rapprocher des 60 i/s. La marge pour une deuxième voie ou des filtres supplémentaires reste faible. Sur Intel, le même traitement représente environ 15 % du temps de la file GPU.

## Latence logicielle sur mire à barres mobiles

Seconde série indépendante de six secondes en mode Vulkan à deux tampons, précédée de deux secondes de mise en régime. Le début correspond à la génération de la mire numérotée sur le Mac. La fin est relevée au retour de l’attente de la clôture Vulkan sur le client. Le calcul inclut génération, compression, transport, décodage et conversion. Il exclut caméra, synchronisation de présentation, sortie HDMI et délai du projecteur.

Douze échanges SSH courts avant et après le test permettent de relier les deux horloges monotones. L’estimation retient le trajet aller-retour le plus court de chaque groupe et interpole le décalage. Le demi-aller-retour le plus élevé des deux sondes donne un ordre de grandeur de l’incertitude de synchronisation. Les centiles portent sur les images effectivement terminées. Une perte d’images peut donc masquer une partie des retards.

| Poste | Flux | Entrée | i/s | Médiane (ms) | P95 (ms) | Demi-aller-retour (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| Pi 4 | OMT | 1080p30 | 29,993 | 24,62 | 30,5 | 0,24 |
| Pi 4 | NDI | 1080p30 | 29,994 | 27,76 | 33,73 | 0,21 |
| Pi 4 | OMT | 1080p60 | 59,622 | 24,43 | 34,23 | 0,17 |
| Pi 4 | NDI | 1080p60 | 60,012 | 25,3 | 30,57 | 0,19 |
| Pi 4 | OMT | 2160p15 | 14,999 | 58,69 | 88,85 | 0,16 |
| Pi 4 | NDI | 2160p15 | 14,988 | 56,44 | 63,86 | 0,17 |
| Intel | OMT | 1080p30 | 29,965 | 12,77 | 18,26 | 0,37 |
| Intel | NDI | 1080p30 | 29,986 | 15,89 | 22,56 | 0,31 |
| Intel | OMT | 1080p60 | 59,515 | 12,22 | 19,47 | 0,34 |
| Intel | NDI | 1080p60 | 59,825 | 13,68 | 18,96 | 0,36 |
| Intel | OMT | 2160p15 | 14,998 | 37,22 | 71,55 | 0,27 |
| Intel | NDI | 2160p15 | 15,005 | 33,96 | 38,82 | 0,3 |

## Mire détaillée en mouvement

Même mesure de six secondes en mode parallèle, avec un motif synthétique à haute fréquence spatiale et temporelle. Ce test sollicite fortement le codage et le transport. Le dernier passage isole le Pi en NDI 1080p30. Les numéros manquants peuvent inclure des sauts de la source.

| Poste | Flux | Entrée | i/s | Manquantes | Médiane (ms) | P95 (ms) | Temps GPU (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Intel | OMT | 1080p30 | 28,969 | 6 | 26,58 | 34,64 | 7,48 |
| Pi 4 | OMT | 1080p30 | 30,026 | 0 | 37,01 | 45,75 | 37,9 |
| Intel | NDI | 1080p30 | 29,98 | 0 | 27,76 | 36,9 | 7,8 |
| Pi 4 | NDI | 1080p30 | 14,401 | 99 | 478,63 | 647,41 | 19,48 |
| Intel | OMT | 1080p60 | 53,266 | 40 | 22,31 | 34,24 | 14,72 |
| Pi 4 | OMT | 1080p60 | 59,323 | 4 | 54,48 | 60,77 | 75,35 |
| Intel | NDI | 1080p60 | 59,995 | 0 | 20,67 | 24,2 | 15,81 |
| Pi 4 | NDI | 1080p60 | 34,413 | 168 | 35,13 | 329,96 | 44,96 |
| Intel | OMT | 2160p15 | 13,657 | 4 | 66,67 | 106,13 | 6,57 |
| Pi 4 | OMT | 2160p15 | 14,994 | 0 | 90,7 | 107,95 | 28,13 |
| Intel | NDI | 2160p15 | 14,991 | 0 | 58,08 | 76,02 | 6,72 |
| Pi 4 | NDI | 2160p15 | 5,778 | 60 | 585,32 | 1347,06 | 11,49 |
| Pi 4 seul | NDI | 1080p30 | 28,351 | 20 | 176,83 | 507,87 | 37,15 |

En 1080p30 détaillé, le Pi seul remonte de 14,40 à 28,35 i/s en NDI. La latence médiane passe de 479 à 177 ms et le P95 reste supérieur à 500 ms. Le retrait du second lecteur coïncide avec cette amélioration sur une seule répétition. La série préliminaire sans conversion GPU donnait déjà 11,09 i/s en NDI sur le Pi avec deux lecteurs. Il faut donc étudier séparément la réception, les files d’attente NDI et le transport. Le shader seul ne rend pas compte des baisses observées.

Sur la mire détaillée à deux lecteurs, privilégier pour le prochain essai l’OMT sur Pi et le NDI sur Intel. Refaire la comparaison sur un extrait représentatif du spectacle pendant au moins 30 minutes avant tout choix permanent. En 1080p60 détaillé, le générateur du Mac a sauté zéro numéro en OMT et un en NDI sur les séquences complètes. Ni le réseau ni le décodeur ne sont isolés par ces compteurs.

La température maximale parmi les relevés de fin de fenêtre sur le Pi est de 51,1 °C. Les contrôles de l’alimentation avant, pendant et après les essais ont donné `throttled=0x0`. Windows n’a fourni aucune mesure thermique au banc.

## Portée et données

Les deux sorties HDMI du Pi étaient déconnectées. Le banc ne valide ni le tearing, ni la synchronisation optique de deux projections, ni la tenue en exploitation longue. Les essais ne couvrent pas deux voies simultanées par station. L’émetteur est le Mac, les caméras sont restées arrêtées. Le test ne mesure pas l’encodage de la webcam Intel ou de la caméra CSI.

Le [relevé TSV](mesures.tsv) contient les observations par fenêtre. Les séries `bars` (7 s par mode), `lat` (6 s, barres), `detail` (6 s, mire détaillée) et `solo` (6 s, Pi seul) utilisent les compteurs décrits ci-dessus. La série préliminaire `first` (10 s, mire détaillée en 1080p30) précède l’ajout des horodatages GPU. Les cellules vides désignent les indicateurs non disponibles. Le premier processus de mesure NDI Windows a nécessité un arrêt après restitution des valeurs. Le banc libère désormais explicitement le runtime NDI et surveille sa fermeture.

- `rate` mesure les images terminées par seconde. `missed`, `duplicates` et `backwards` utilisent le compteur 16 bits dans la mire.
- `input50_ms` mesure le temps médian dans le rappel d’entrée, qui inclut le décodage VMX en OMT ou la copie d’une image déjà décodée en NDI. Ces deux coûts ne sont pas directement comparables.
- `p50_ms` et `p95_ms` mesurent le traitement après ce rappel d’entrée, avant présentation. `interval95_ms` décrit les intervalles entre deux images terminées et `late` compte ceux dépassant une période et demie.
- `gpu_duty_pct` décrit la part de la fenêtre couverte par les commandes du banc, `temp` la température du SoC du Pi en fin de fenêtre, en degrés Celsius. La température Windows n’a pas été relevée.
- `latency50_ms` et `latency95_ms` décrivent le trajet depuis le Mac. `drift_ms` exprime la variation estimée du décalage d’horloge, qui inclut l’incertitude réseau.
