# AtlasMedAI Dental V1.2 — pathologies CBCT 3D, édition de recherche
Version logicielle, non clinique. Les fonctions V1.1 et le visualiseur anatomique 3D V1.0 sont conservés. Aucun résultat pathologique réel nouveau dans cette version.

## Pistes prioritaires, vérifiées dans les publications
1. **PAL-Net** — Fu et al., Clinically Oriented CBCT Periapical Lesion Evaluation via 3D CNN Algorithm, J Dent Res, DOI 10.1177/00220345231201793. véritable détection et segmentation 3D de lésions périapicales. L'article fournit un lien vers données et poids https://drive.google.com/drive/folders/1QG142OUhcfcyh9beqY97QwfKEfwy6K4A ; l'accès à son contenu n'a pas pu être vérifié. Le README actuel du dépôt https://github.com/ahukui/Clinically_Oriented_CBCT_Periapical_Lesion_Evaluation_via_3D_CNN_Algorithm demande de solliciter les poids et une partie des données auprès de qikuizhu@163.com. Aucune licence commerciale vérifiée, aucun checkpoint téléchargé ou exécuté. Priorité 1 : obtenir autorisation, poids et échantillon annoté, auditer le code (prétraitement, grille, post-traitement, dépendances, chargement des poids), tester CPU puis GPU.
2. **DOLCHID**, Huang et al., Scientific Data 13, 758 (2026), DOI 10.1038/s41597-026-07112-7. Article : 262 paires CBCT/histologie avec masques de lésions vérifiés par experts : kystes dentigères (44), radiculaires (54), kératokystes odontogènes (92), améloblastomes (72). https://github.com/ZimoHZM/DOLCHID et https://doi.org/10.6084/m9.figshare.30156622. Fichiers, modalités d'accès et licence non vérifiés, aucun téléchargement. Le dépôt ne fournit pas de checkpoint de segmentation 3D confirmé. Priorité 2 : vérifier droits de recherche/entraînement/commercialisation et obtenir les volumes/masques. Un entraînement binaire de lésion ne différencie pas les types et ne constitue pas un diagnostic histologique. Le dataset décrit des cas atteints ; il faut ajouter des examens négatifs complets annotés pour étudier les faux positifs.
3. **Öksüzoğlu et al.**, Fully automated 3D segmentation of periapical lesions on CBCT images using nnU-Net v2, BMC Medical Imaging (2026), DOI 10.1186/s12880-026-02316-0. 140 examens annotés, données sur demande auprès de hasanoksuzoglu@gazi.edu.tr ; poids non confirmés publiquement. Demander les poids et modalités d'utilisation.
4. Calazans et al. 2022, https://github.com/felipebsferreira/periapical-lesion-dataset : 1 000 paires de coupes coronales/sagittales, pas un dataset de masques volumiques. Accès sur demande et restrictions commerciales. Exclu pour notre cible de segmentation 3D.
5. Les caries 3D restent sans moteur préentraîné vérifié et sans jeu de masques volumétriques autorisé identifié dans ces recherches. Ne pas recycler le modèle panoramique V1.1 sur des coupes CBCT.

## Nouveau pipeline d'entraînement et de mesure
- pathology_training.py vérifie les manifests, SHA-256, grilles physiques, masques binaires, annotations complètes déclarées, provenance et droits déclarés. Format NIfTI nnU-Net v2. Séparation train/validation/test par groupe patient déclaré et détection des doublons binaires. Pas de preuve de désidentification ni de vérification juridique automatique ; doublons réencodés et erreurs d'identifiants non détectés.
- Test séparé des données train/validation ; split nnUNet explicite en un fold. Masques négatifs autorisés uniquement lorsqu'ils sont exhaustivement annotés selon le protocole. Trois cibles distinctes, à préparer chacune dans un répertoire séparé : odontogenic_lesion_3d (binaire), periapical_lesion_3d, caries_3d. Pas d'entraînement multiclasses.
- Évaluation : Dice par examen (non défini si deux masques vides), volumétrie, détection des composantes connexes 6-voisins, appariement bijectif à seuil IoU exploratoire .1 configurable, sensibilité/précision par lésion et faux positifs/examen. Ce seuil est un choix technique à valider, pas une norme clinique. Les masques test ne doivent pas servir à choisir les hyperparamètres ; validation indépendante requise.
- run_pathology_gpu.sh prépare les plans, entraîne nnU-Net 3d_fullres fold 0, prédit sur le test et évalue en commandes séparées ; pas de cloud ouvert, aucun paiement ni action sur un serveur. Le lancement GPU refuse le mode synthetic_test. Entraînement et prédiction GPU non exécutés ici ; le planificateur par défaut nnU-Net 2.6.2 est une base de comparaison, non un choix optimisé.
- pathology_cbct.py accepte maintenant une classe binaire odontogenic_lesion_3d, sans classification histologique. La liaison des sorties des futurs modèles à un cas, l'overlay de pathologies 3D et le retour DICOM doivent encore être validés de bout en bout sur des données réelles autorisées.

## Reproduction
Installer PyTorch compatible avec le serveur puis les dépendances existantes et requirements-toothseg-v1.txt. Créer un manifeste conforme à pathology_manifest.example.json avec les vrais chemins et SHA-256 (sha256sum), les groupes patients pseudonymisés et la référence des droits. Le JSON exemple est vide volontairement, sans fausse donnée.
```
python pathology_training.py prepare /path/manifest.json /path/new-prepared
./run_pathology_gpu.sh /path/new-prepared preflight
./run_pathology_gpu.sh /path/new-prepared preprocess
# Après validation des droits, du split et des ressources GPU seulement :
./run_pathology_gpu.sh /path/new-prepared train
./run_pathology_gpu.sh /path/new-prepared predict
./run_pathology_gpu.sh /path/new-prepared evaluate
```

## Résultats réellement obtenus
38 tests automatisés passent (35 régression + 3 nouveaux tests regroupant plusieurs contrôles). nnU-Net 2.6.2 a exécuté son contrôle d'intégrité, fingerprint, planification 3D et prétraitement sur trois volumes d'entraînement/validation synthétiques (deux autres réservés au test). Le split explicite est conservé. PyTorch 2.16.0+cpu ; CUDA indisponible. Log NNUNET_SMOKE_V12.txt. Aucun entraînement effectué, aucun score de performance pathologique revendiqué ; les métriques des tests unitaires portent sur tableaux artificiels seulement.

## Prochaine étape
Obtenir PAL-Net, vérifier les poids et leurs droits, reproduire un cas public de référence sur CPU si faisable. Ensuite louer un GPU pour les volumes complets DentalSegmentator + ToothSeg + PAL-Net, et l'évaluation indépendante. En parallèle, préparer la voie d'entraînement DOLCHID si les données et les droits sont obtenus. Pas de données de patients identifiables sur Vast.ai. Pas d'usage clinique avant validation et conformité.

## Brouillon de demande aux auteurs PAL-Net (non envoyé)
Subject: Request for PAL-Net pretrained weights and research sample data

Dear Dr. Zhu,

I am contacting you on behalf of AtlasMedAI, a medical imaging AI integration company based in Morocco. We are developing a research prototype for volumetric dental CBCT analysis and are interested in reproducing your PAL-Net work on periapical lesion detection and segmentation (DOI: 10.1177/00220345231201793).

Could you kindly share the pretrained model weights, a small de-identified reference dataset with segmentation masks, and the corresponding inference/preprocessing instructions? We would also appreciate clarification of the software, model-weight and dataset licenses, including whether commercial integration would be permitted under a separate agreement.

Our immediate objective is technical reproduction and independent research validation, not clinical deployment.

Thank you for your time. We would be pleased to discuss potential research collaboration.

Best regards,
AtlasMedAI

Chaque entrée de cases comprend case_id (unique ASCII), patient_group (pseudonymisé stable par patient), split (train, val ou test), image et mask (chemins relatifs *.nii.gz sous le dossier manifeste), image_sha256, mask_sha256 et annotation_complete (true uniquement si annotation de la cible exhaustive). Utiliser un manifeste séparé par cible. Le cas d'un masque vide ne signifie pas absence d'autres pathologies.
