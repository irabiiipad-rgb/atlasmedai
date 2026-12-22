# AtlasMedAI Dental V1.4 — recherche exclusivement
Les quatre modules demandés sont implémentés sans GPU à partir de V1.3. La détection des pathologies 3D reste non évaluée, les repères artificiels ne sont pas inclus dans le diagnostic. La source anatomique est le ROI public STS-3D-Tooth ; les 13 régions ToothSeg et 9 positions FDI candidates préexistantes ne sont pas validées. La chaîne DICOM utilise un autre examen, entièrement artificiel, avec ses propres UID. Aucun mélange de dossiers ni création de fausses références DICOM pour le CBCT public NIfTI.

## 1 — Rapport dentaire structuré
Dans le viewer autonome (example/research-v14/viewer.html), ouvrir MPR · mesures · rapport puis descendre au rapport. 32 positions FDI, couleurs distinguant région candidate, doublon et non prédite ; les positions non prédites ne sont pas des dents absentes. Sélection d'une région et passage au voxel représentatif dans les 3 plans. La liste par région affiche les mesures physiques du masque et le bord ROI. Pour chaque dent : statut de revue, six catégories manuelles (caries, périapical, parodonte, résorption, fracture, restauration/endodontie), note et priorité choisies par le relecteur. Valeur par défaut non évaluée ; aucune annotation clinique automatique. Les données manuelles sont séparées des sorties IA. Rapport JSON exportable avec la géométrie, le SHA-256 source, mesures, notes, revue et état d'attestation. Impression navigateur proposée, PDF issu de la fonction d'impression, pas un PDF clinique signé. Les modifications sont en mémoire de la session du navigateur ; exporter le JSON avant de fermer. Pas d'import de rapport, base de données ou persistance serveur dans cette version.

## 2 — Mesures
- Distance 3D entre deux voxels sélectionnés via les coupes et angle entre trois voxels (2e = sommet) ; repère physique LPS, espacement, origine et matrice de direction. Ligne affichée si les points sont dans le même plan ; pour les points de plans différents, navigation et valeur spatiale. Les mesures sont liées manuellement à une FDI, facultativement.
- Volume de masque : nombre de voxels × volume d'un voxel. Boîte englobante orientée selon les axes de l'image : ce ne sont pas des dimensions anatomiques standardisées ni la longueur d'une racine. Une région tronquée est signalée si elle touche le bord du ROI.
- Code Python indépendant de mesure, tests sur géométrie anisotrope/rotation et angle dégénéré. Pas de mesures cliniques d'implantologie, de perte osseuse, de distance de sécurité ou de planification chirurgicale validées.

## 3 — Assistance au plan
Le système prépare une liste de tâches de revue à partir des priorités choisies manuellement, sans recommander automatiquement d'acte. La personne peut renseigner l'acte envisagé, la revue ou le suivi dans une tâche personnelle. Chaque tâche doit être retenue pour revue ou écartée, et au moins une tâche retenue, texte non vide, identifiant de relecteur et case d'attestation nécessaires pour attester. Tout changement du dossier, des mesures, des observations, du relecteur ou de la liste annule l'attestation. Le brouillon reste exportable avec état explicite draft_unverified ; même après attestation recherche, clinical_validation reste false. Cette attestation locale ne prouve pas l'identité/qualification du praticien, n'est ni une signature électronique ni une validation clinique. Verrou clinique avec authentification praticien, contrôle d'autorisation serveur et audit inviolable à développer avant tout pilote clinique.

## 4 — DICOM par couches
dicom_layers_v14.py exporte 4 objets SEG binaires (fusion de 5 segments, anatomie 2, dents 2, repère artificiel 1) et 12 SC avec légende incrustée, plus un Comprehensive SR non vérifié avec valeurs NUM en mm3 et références IMAGE vers chacun des 5 segments du SEG fusionné. Références aux SOP Instance UID de la source ordonnée et même Study/Frame of Reference pour le SEG. Empreinte source : UID, géométrie, pixels, format et rescale ; contrôle des masques par SHA-256/grille physique exacte. Les masques recouvrants sont conservés, relecture par UID de source exactement identique au masque initial, SegmentsOverlap YES pour la fusion.
- Exemples : example/dicom-v14/source (12 images CT synthétiques), manifest.json, mask-*.nii.gz, derived (17 DICOM). Ne jamais utiliser les fichiers de test comme vraies images patient. Le SR de test contient les mesures des masques synthétiques, pas les observations du viewer CBCT NIfTI.
- Test C-STORE local sur 17 instances et comparaison UID. Pas de démonstration d'interopérabilité universelle, pas de validation d'un PACS client ni retour clinique. L'import réel demeure bloqué par les garde-fous synthétiques existants. Le choix rendu SEG+SR+SC ne garantit pas que le PACS d'un dentiste les affichera.
- Docs techniques : https://highdicom.readthedocs.io/en/stable/seg.html (highdicom 0.29.1).

## Reproduction
```
python -m pip install -r requirements.txt
python research_workspace.py example/research-v13-input /tmp/atlas-v14 --demo-overlay
python dicom_layers_v14.py fixture /tmp/atlas-dicom-v14
python dicom_layers_v14.py export /tmp/atlas-dicom-v14/source /tmp/atlas-dicom-v14/manifest.json /tmp/atlas-dicom-v14/derived
python -m unittest discover -s tests -v
```
Le test navigateur optionnel tools/browser_smoke_v14.py requiert Playwright et Chromium. Pas de GPU. La V1.4 ne se présente pas comme un produit médical.

## Vérifications exécutées
45 tests Python réussis : régression V1.3 (41) + quatre groupes V1.4 incluant calcul physique, rapport, segmentation multipiste et SR, C-STORE 17 objets, refus empreinte source et grille modifiée. Dans le navigateur, vérification des 32 FDI, sélection des régions ambiguës, saisie manuelle des catégories et priorité, création des tâches, bouton d'attestation bloqué puis disponible, invalidation sur édition, mesure de 10 voxels = 3.50 mm et export JSON. Les champs texte sont alimentés par événements DOM dans le test automatisé (le Chromium headless de cet environnement ne saisissait pas le texte via Playwright) ; les clics et sélecteurs sont testés normalement. L'impression via navigateur et la saisie clavier dans un navigateur utilisateur standard n'ont pas été validées physiquement.
