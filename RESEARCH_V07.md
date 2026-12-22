# V0.7 — Premier CBCT réel de recherche, superposition multimodèle

Cette version conserve le circuit DICOM/PACS de la V0.6, réservé aux données synthétiques. Elle ajoute un circuit de recherche NIfTI indépendant, **sans créer de faux DICOM, sans remplacer l'identité des données et sans autoriser de dossier patient**. Aucun usage clinique, aucune recommandation thérapeutique.

## Données et attribution
- Wang Y. et al., "A multi-modal dental dataset for semi-supervised deep learning image segmentation", Scientific Data 12, 117 (2025), DOI 10.1038/s41597-024-04306-9. Source https://zenodo.org/records/10597292 ; miroir https://huggingface.co/datasets/MedOtter/STS-3D-Tooth .
- STS-3D-Tooth, ROI_L_017, licence CC BY 4.0 selon la fiche du jeu de données ; le ROI est une acquisition CBCT de recherche et non un examen clinique complet. Sélectionné avant inférence car c'était le fichier ROI annoté le moins volumineux dans le listing du miroir.
- Source : https://huggingface.co/datasets/MedOtter/STS-3D-Tooth/resolve/main/ROI/Labeled/Image/ROI_L_017.nii.gz
- Référence : https://huggingface.co/datasets/MedOtter/STS-3D-Tooth/resolve/main/ROI/Labeled/Mask/ROI_L_017.nii.gz
- SHA-256 de la source : c18edd22dd2adeba7f96b5d56dc1c14ab74dfd2e39bec686e51061f5a117332a ; référence : e37c5035e3add28d328455757a96fcd68bfcf070b1d5b055c1731410a7465601.
- Volume brut 512×512×400 ; espacement 0,078125×0,078125×0,15 mm. Pour CPU, réorientation LPS et rééchantillonnage linéaire image / plus proche voisin masque à 0,35 mm, grille 115×115×172. Préparation reproduite exactement. Couverture physique approximativement conservée ; rééchantillonnage implique perte de détails. Le masque de référence contient deux classes non nulles, évaluées uniquement comme premier plan binaire, sans associer les classes aux FDI.
- Le fichier source NIfTI et les poids tiers ne sont pas redistribués. Le viewer contient des coupes dérivées avec attribution ; les modèles et masques restent à usage recherche. Voir https://creativecommons.org/licenses/by/4.0/ .

## Exécution réelle
DentalSegmentator fold_0 (poids conservés depuis V0.2), inférence sur tout le ROI rééchantillonné, deux patches CPU, TTA désactivé, 17,7 s de calcul des patches. ToothSeg fold_5 branche sémantique, poids authentiques fournis par l'utilisateur en V0.3 : le premier essai à taille de tuile officielle 256³ n'a pas produit de sortie (limitation de ressources probable). L'essai CPU expérimental a remplacé cette taille par 80×160×160 d'après le plan de base, cinq patches, 35,1 s de calcul. Les résultats sont ramenés à la même grille physique ; aucun écrasement mutuel des labels. **La branche instance/frontière et l'autocorrection ToothSeg n'ont pas été exécutées de bout en bout.** La numérotation affichée est une liste de classes candidates brutes, non des dents confirmées.
Les classes de segmentation anatomique et de numérotation restent séparées dans model_layers.npz, avec origine/spacing/direction vérifiés. Viewer HTML autonome : neuf coupes réparties régulièrement par plan, choix axial/coronal/sagittal, curseur et couches indépendantes, dont référence optionnelle. Pas de reconstruction 3D du viewer.
## Mesures sur UN seul ROI
Voir example/research-v07/report.json. Recouvrement binaire dentaire avec le masque publié : DentalSegmentator Dice 0,799, précision de voxels 0,979, rappel 0,675 ; ToothSeg sémantique expérimental Dice 0,663, précision 0,988, rappel 0,499. Concordance binaire entre prédictions Dice 0,819. Ces métriques sont exploratoires, dépendantes de l'étendue des annotations de référence et du rééchantillonnage. Elles ne sont pas des estimations de sensibilité/spécificité cliniques, ne représentent pas la performance globale ni une comparaison équitable des modèles complets. Pas de conclusion sur présence/absence d'une dent, d'un canal ou d'une pathologie.
## Pathologies et plan de traitement
Aucun nouveau modèle de pathologie 3D préentraîné à la fois téléchargeable, vérifié et adapté n'a été retenu dans cette version. Piste : https://github.com/felipebsferreira/periapical-lesion-dataset (paires de coupes, classification, pas une segmentation de volumes déjà intégrable). ToothFairy3 https://toothfairy3.grand-challenge.org/dataset/ : accès avec inscription et licence non commerciale. Ne pas confondre anatomie segmentée et diagnostic. La synthèse technique du rapport fournit seulement les statistiques calculées et une liste d'éléments à vérifier par un professionnel. Aucun plan thérapeutique généré.
## Reproduction
Préparer Python 3.12 + dépendances V0.6 et nnunetv2 2.6.2 + PyTorch CPU. Vérifier provenance/licences des modèles et des données. Les scripts de recherche ne modifient pas les barrières DICOM de V0.6.
```sh
python research_cbct.py prepare ROI_L_017.nii.gz ROI_L_017_mask.nii.gz research-run
python infer_dental.py /chemin/DentalSegmentator/nnUNetTrainer__nnUNetPlans__3d_fullres research-run/source.nii.gz research-run/dental --device cpu
python toothseg_adapter.py branch /chemin/ToothSeg/Dataset121_ToothFairy2_Teeth/nnUNetTrainer_onlyMirror01_DASegOrd0__nnUNetPlans__3d_fullres_resample_torch_256_bs8_ctnorm research-run/source.nii.gz research-run/tooth_semantic --device cpu --experimental-cpu-tiles
python research_cbct.py report research-run research-output
python -m unittest discover -s tests -v
```
## Suite
GPU pour test complet ToothSeg et validation de la numérotation, plusieurs examens annotés représentatifs avec revue indépendante, import/export DICOM natif à partir de volumes de recherche réellement DICOM sous un protocole séparé, modèle pathologies avec droits et validation, puis gouvernance multiclient/cybersécurité. Aucun achat ni déploiement externe.
