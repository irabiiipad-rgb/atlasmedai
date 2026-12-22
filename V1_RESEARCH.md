# AtlasMedAI Dental V1.0 — édition de recherche locale

**Cette numérotation est une version logicielle du prototype, pas une mise en service clinique.** Les circuits de recherche et DICOM sont distincts. Aucun examen patient identifiable, aucune recommandation thérapeutique, aucun diagnostic clinique, aucune connexion à un PACS tiers ou mise en ligne.

## Livrables
- Viewer autonome 3D / MPR synchronisé : rotation, zoom, couches indépendantes, opacité osseuse, classes FDI candidates, trois plans avec accès à toutes les coupes, fenêtre d'affichage, repères synchronisés, rapport JSON.
- Résultats réels sur ROI STS-3D-Tooth ROI_L_017 (Wang et al., DOI 10.1038/s41597-024-04306-9, CC BY 4.0). Les données et l'attribution sont décrites dans RESEARCH_V07.md.
- Pipeline local DICOM SC/SEG/SR non vérifié, réception/retour C-STORE, file persistante, Orthanc et OHIF (démonstration V0.6 sur cas synthétiques). Les garde-fous refusent les données patient et les séries dérivées. La V1 n'est pas un test d'interopérabilité universelle.
- Caries 2D : preuve de fonctionnement du réseau sur une radiographie de démonstration en V0.4, pas de validation clinique. Ce modèle ne reçoit jamais un volume CBCT.
- Détection des caries 3D, lésions périapicales et autres pathologies : non évaluées, et aucun score fictif. Le rapport l'indique explicitement.
- Aucun plan de traitement proposé. L'évaluation experte et les données cliniques nécessaires n'ont pas été obtenues.

## Exécution ToothSeg
Branches sémantique et border-core exécutées séparément sur CPU avec poids officiels fold_5. Taille des tuiles expérimentale (80×160×160 et 80×160×192), TTA désactivée ; sortie différente de la configuration de production officielle GPU. Le post-traitement upstream convertit les régions en instances, les rééchantillonne sur la grille source et assigne les classes à l'aide des probabilités, distributions et règles du modèle. Le résultat indique les FDI candidates uniquement ; la référence de ce ROI ne permet pas de valider leur numérotation.

Pour reproduire, utiliser les poids ToothSeg fournis, le dépôt MIC-DKFZ/ToothSeg (Apache-2.0 pour le code) et les versions des dépendances des versions précédentes. Les checkpoints et données d'entraînement peuvent être soumis à des droits distincts ; vérifier avant exploitation commerciale. Ne charger que des checkpoints dont l'origine et l'intégrité sont vérifiées.
```
python finalize_toothseg.py /chemin/run /chemin/ToothSeg-main
python research_workspace.py /chemin/run example/research-v1
```
Le dossier run est décrit par RESEARCH_V07.md, et contient en plus semantic/case.nii.gz + case.npz, border/case.nii.gz et instance_input.nii.gz. La probabilité complète n'est pas redistribuée. Les logs d'exécution et les masques finaux sont inclus dans le package de recherche.

## CBCT complet : échec documenté
Le volume public de démonstration PreDentalSurgery.gipl.gz du module SampleData de 3D Slicer a été téléchargé et SHA-256 vérifié : 7bfa16945629c319a439f414cfb7edddd2a97ba97753e12eede3b56a0eb09968. Taille 360×360×330, espacement 0,5 mm. Le test CPU DentalSegmentator, fold_0, sans TTA, tile_step=1 (expérimental) s'est terminé avec code 137, compatible avec une interruption par limite mémoire. Aucun résultat disponible ou redistribué ; ne pas considérer comme testé. Les intensités de ce CBCT ne sont pas assimilées à des HU vérifiés. Source : https://github.com/Slicer/Slicer/blob/main/Modules/Scripted/SampleData/SampleData.py
La reprise exige un environnement disposant de suffisamment de RAM/GPU et des examens complets autorisés, idéalement annotés, pour mesurer les performances. Un serveur GPU n'est pas acheté ni déployé par cette livraison.

## Conditions avant pilote patient
1. Vérifier droits des checkpoints, datasets et dépendances pour l'usage visé ; modèles de pathologies 3D réellement préentraînés + validation indépendante.
2. Tests complets GPU, calibration des performances sur différents appareils, artéfacts, FOV et populations ; examen par dentiste/radiologue.
3. DICOM natif : prouver identité et géométrie, compatibilité SEG/SR sur chaque PACS ciblé, et mécanisme fiable de fin de série. Le C-STORE de démonstration n'atteste pas la compatibilité du produit avec tous les PACS.
4. Passerelle locale, TLS/VPN, authentification, séparation des tenants, chiffrement stockage, gestion des secrets, journalisation, sauvegarde/restauration, procédures d'incident ; évaluation de sécurité avant exposition réseau.
5. Conformité au contexte réglementaire et protection des données de santé, documentation clinique et gestion des risques adaptées aux usages. Ne pas utiliser le prototype pour soigner un patient.

## Résultats mesurés
- 5 tuiles sémantiques (35 s de calcul), 28 tuiles border-core (environ 4 min de calcul), post-traitement amont exécuté avec succès.
- 15 régions avant correction, 2 rejetées comme arrière-plan, 13 régions retenues. 9 classes FDI distinctes ; les classes 31, 33, 42 et 44 apparaissent dans deux régions chacune. Ce sont des ambiguïtés, non des dents supplémentaires. Le visualiseur conserve les régions distinctes et ne confirme pas leur identité.
- Dice binaire sur un ROI unique : DentalSegmentator 79,9 %, ToothSeg sémantique 66,3 %, ToothSeg autocorrigé 79,8 %. Différence sémantique/corrigé +13,5 points de pourcentage (arrondi). Aucun score de numérotation, de pathologie ou de généralisation.
