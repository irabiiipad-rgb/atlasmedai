# V0.3 — intégration ToothSeg (recherche)
Archive officielle reçue via Google Drive : 920019129 octets, MD5 5d8dd061cce9529943567aeba3271143, identique à celui affiché sur Zenodo record 14893540. Extraction des deux plans et checkpoint_final.pth fold_5. Aucun poids redistribué ici.
Source code : https://github.com/MIC-DKFZ/ToothSeg (archive ToothSeg-main.zip fournie). Poids : https://zenodo.org/records/14893540. Licence commerciale des poids à confirmer.
Test CPU réussi des deux vrais checkpoints : entrée tenseur zéros 64x64x64, sortie 33 canaux sémantiques et 3 canaux instance, valeurs finies. Ceci n'est PAS une segmentation 3D complète ni une validation clinique. Le plan officiel demande des blocs 256^3 et 192^3 respectivement. Les performances cliniques ne peuvent être déduites de ce test.
La découverte automatique de trainers dans nnU-Net 2.6.2 importait des dépendances incompatibles avec le runtime CPU. L'adaptateur instancie explicitement l'architecture selon les plans/checkpoints officiels, avec chargement strict des poids.
Le flux complet GPU est préparé mais non exécuté : prétraitement, branche sémantique avec probabilités, rééchantillonnage 0,2 mm, branche border/core, conversion en instances via le code officiel, retour sur grille source par voisin le plus proche, assignation via process_case officiel et distribution ToothFairy2, contrôle géométrie, import des masques.
Le rééchantillonnage SimpleITK est une adaptation du script officiel, à comparer avec la référence en test GPU.

## Reproduire le probe
Installer torch CPU compatible + torchvision CPU compatibles, puis requirements.txt et nnunetv2==2.6.2. Décompresser le ZIP de poids officiel à part.
    python toothseg_adapter.py probe /path/to/ToothSeg --device cpu

## Flux full volume (GPU, non validé)
Installer dépendances compatibles, y compris celles du dépôt ToothSeg, disposer des poids et code source en local. Utiliser UNIQUEMENT les données synthétiques fournies.
    python toothseg_adapter.py run example/source /path/to/ToothSeg /path/to/ToothSeg-main tooth-results --expected 12 --device cuda
    python pipeline.py example/source fused --expected 12 --model /path/to/DentalSegmentator/trained_folder --device cuda --mask ToothSeg tooth-results/final/case.nii.gz
Cette seconde commande fusionne les résultats dans un seul DICOM SEG et des SC avec légendes d'après l'odontogramme FDI. Le test de fusion est fait sur des masques de test géométriques avec des classes FDI, pas sur des prédictions ToothSeg complètes.
Le modèle ne détecte pas la carie. DENTEX, Orthanc/OHIF, automatisation clinique, sécurité et conformité restent à réaliser.
