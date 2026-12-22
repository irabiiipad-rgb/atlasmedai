# Registre de modèles (recherche, sans patients)

## DentalSegmentator
Source : https://github.com/gaudot/SlicerDentalSegmentator
Poids testés : https://github.com/gaudot/SlicerDentalSegmentator/releases/download/v1.0.0-alpha/Dataset111_453CT_v100.zip
SHA256 constaté du ZIP : 779fc3fffb4ee3caa371f7602520c5a254ad8d8618aead98e79d69e9874b7d35
Ce hash documente le fichier obtenu, ne constitue pas une signature de l'éditeur.
Archive : fold_0 uniquement. Ne pas demander fold all.
Adaptateur single-case : infer_dental.py, nnUNet 2.6.2. Désactive TTA uniquement pour smoke test.
Le modèle préentraîné retrouve 5 classes, non des pathologies. Licence commerciale des poids à confirmer.

## ToothSeg
Source : https://github.com/MIC-DKFZ/ToothSeg
Poids : https://zenodo.org/records/14893540
Script officiel : https://github.com/MIC-DKFZ/ToothSeg/blob/main/scripts/inference_generel.sh
Deux branches (sémantique et instances) et post-traitement de correspondance des labels. Ne pas confondre une branche seule avec ToothSeg complet.
Le téléchargement direct a été tenté et a renvoyé HTTP 403 dans cet environnement. Un masque final ramené à la grille du CT peut être importé via le contrat --mask de pipeline.py; géométrie vérifiée. Aucun checkpoint ToothSeg livré ni exécuté.

## DENTEX
Challenge : https://github.com/ibrahimethemhamamci/DENTEX
Il s'agit d'un benchmark et pas d'un produit prêt à exécuter. Exemple d'implémentation : https://github.com/ImDannyVilla/DENTEX-Dental-Pathology-Segmentation
Cette implémentation rapporte des performances très faibles sur caries profondes (Dice 0.137 sur sa validation). Ne pas retenir pour un pilote sans benchmark indépendant. Ne pas transposer un modèle panoramique à un volume CBCT.
Aucun modèle DENTEX n'a été installé ou exécuté. Le composant pano.py définit un contrat d'import de résultats 2D liés au SOP Instance UID exact; il ne génère pas de faux diagnostic.

## Conditions avant exploitation
Droits du code + poids + dépendances + données, validation clinique sur appareils pertinents, conformité réglementaire, tests de sécurité, gouvernance des données.
