# AtlasMedAI Dental — V1.5 — Recherche

**V1.5 :** voir V15_RESEARCH.md : poste de travail 3D + MPR, odontogramme synchronisé, synthèse anatomique et contrôles techniques préremplis.

**V1.4 :** voir V14_RESEARCH.md : rapport dent par dent, mesures, tâches de revue avec attestation locale, export DICOM multicouches synthétique.
**V1.3 :** voir V13_RESEARCH.md pour la fusion des couches volumétriques et la navigation des repères artificiels entre 3D et MPR. PAL-Net non exécuté.
**V1.2 :** voir V12_RESEARCH.md pour les modèles CBCT pathologiques identifiés, la préparation des données, la chaîne nnU-Net et le protocole de validation. Aucun nouveau résultat clinique.
**V1.1 :** voir V11_RESEARCH.md pour le détecteur panoramique CPU, l’odontogramme, les rapports de recherche et l’adaptateur de masques CBCT.
**V1.0 recherche locale :** voir V1_RESEARCH.md ; aucune utilisation clinique, aucun déploiement externe.
**Mise à jour V0.7.1 :** voir RECONSTRUCTION_V071.md pour les surfaces 3D interactives et les STL issus du CBCT de recherche.
**Mise à jour V0.7 :** voir RESEARCH_V07.md pour le premier CBCT réel de recherche, les annotations superposées et leurs métriques exploratoires.

**Mise à jour V0.6 :** voir ORTHANC_V06.md pour le PACS Orthanc réel, DICOMweb et le viewer OHIF testés.

**Mise à jour V0.5 :** voir ORCHESTRATION_V05.md pour le moteur de traitement, la file SQLite, le tableau de bord et la démonstration C-STORE.

**Mise à jour V0.4 :** voir CARIES_V04.md pour la détection 2D réelle et le retour DICOM vérifié.

**Mise à jour ToothSeg :** voir TOOTHSEG_V03.md pour les nouveaux tests réels des deux réseaux et les limites du flux complet. Le reste de ce README documente la V0.2 conservée.
Prototype de recherche. Les versions initiales utilisent des données synthétiques ; la V0.7 utilise un CBCT public de recherche. Non destiné au diagnostic.

## Installation et test
Python 3.11/3.12 (testé en 3.12). Dans un environnement virtuel :
    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    python demo.py

La démo V0.1 reste disponible. Pour la V0.2 :
    python dental.py synthetic scanner
    python pipeline.py scanner result --expected 12 --demo
Les masques géométriques fictifs sont identifiés explicitement. Les 12 SC sont complétés par un SEG binaire et un SR non vérifié (14 DICOM).

## Exécution authentique DentalSegmentator
Installer PyTorch adapté au matériel puis nnunetv2==2.6.2. L'installation CPU testée ici a utilisé l'index PyTorch CPU et torch 2.16.0+cpu.
Télécharger les poids officiels, vérifier les droits d'utilisation et l'intégrité avant de charger les checkpoints :
https://github.com/gaudot/SlicerDentalSegmentator/releases/download/v1.0.0-alpha/Dataset111_453CT_v100.zip
Décompresser. Le chemin modèle est Dataset111_453CT/nnUNetTrainer__nnUNetPlans__3d_fullres (plans.json, dataset.json, fold_0).
    python pipeline.py scanner result-real --expected 12 --model PATH_TO_MODEL --device cpu
Le test utilise le fold 0 et désactive TTA pour réduire le temps de calcul. Le mode GPU cuda devra être validé sur un serveur équipé.
Le test réalisé : 4 patches en 34 secondes de calcul sur CPU, sur un CT synthétique de 12 coupes; le flux complet est plus long. Ce temps ne représente PAS un examen CBCT complet.
Les DICOM sources et sorties de cette exécution sont inclus dans example/ (SC créés avant ajout de la légende détaillée). Ne pas interpréter les masques sur le volume fictif.
Le téléchargement officiel des poids a réussi, mais ils ne sont pas redistribués dans ce ZIP. Voir models.md.

## Fusion multimodèle
pipeline.py accepte --mask NOM_MODELE MASQUE_NIFTI plusieurs fois. Les masques doivent être des labelmaps entières sur la grille physique exacte du CT de test. Le SEG conserve des segments séparés; le SC affiche des contours avec légende. Les pixels de SC ne sont pas diagnostiques. Les contours peuvent se recouvrir et le SEG permet de récupérer les masques séparés. Le mode --demo est interdit avec les modèles.
Le modèle ToothSeg complet exige ses deux branches et le post-traitement officiel; seules l'importation et la fusion de masques externes sont codées/testées, pas l'inférence ToothSeg.
Le module pano.py reçoit une image DICOM 2D synthétique et un manifeste de masques .npy lié au SOP Instance UID exact. Pas d'inférence DENTEX, pas de fusion a priori de 2D et 3D. Format manifeste :
    {"source_sop_instance_uid":"<UID exact>","mode":"research","masks":[{"file":"mask.npy","model":"External research model","label":"Research mask"}]}
Chaque masque doit couvrir exactement les pixels de l'image source. SR et SC sont générés.

## C-STORE local
Lancer dans 2 terminaux :
    python dental.py receive inbox --port 11112 --aet ATLAS_AI --caller TEST_SCANNER
    python dental.py receive pacs --port 11113 --aet TEST_PACS --caller ATLAS_AI
Puis :
    python dental.py synthetic scanner
    python dental.py send scanner
Repérer les Study/Series UID affichés par le générateur :
    python pipeline.py inbox/STUDY/SERIES result --expected 12 --demo --return-port 11113
Le nombre attendu doit être connu du workflow, jamais deviné. Le traitement est déclenché explicitement, pas par horloge.
Pour Orthanc, configuration locale proposée dans deploy/; Docker absent ici donc non testée avec le logiciel réel. OHIF également non testé.

## Résultat technique
6 tests automatisés réussis : C-STORE, association refusée, identité synthétique, géométrie, données de SEG relues pixel par pixel, SR non vérifié, import masque 3D et association 2D au bon UID.
14 objets issus de l'inférence DentalSegmentator authentique, sur CT synthétique, transmis à un Storage SCP local; tous les SOP Instance UID reçus correspondent aux fichiers envoyés.
Les copies réelles de DICOM générés et les journaux sont inclus. Aucun résultat clinique ni preuve de performance diagnostique.

## Limites et sécurité
Localhost uniquement; AE Title n'est pas une authentification forte. Pas de TLS, stockage médical sécurisé, anonymisation, multi-tenant, autorisation clinique, PACS commercial validé. N'envoyer aucun vrai dossier patient. Refus automatique des identifiants hors jeu synthétique, des entrées dérivées, des séries incohérentes. SC fixe, SEG/SR à valider auprès des viewers cibles, codes de recherche locaux. Ne pas faire passer cet environnement pour un produit médical.
CT simple frame non compressé, sans inclinaison; pas de CBCT propriétaire ni Enhanced CT. L'interface graphique, le déclenchement automatique, les modèles ToothSeg/DENTEX, la compatibilité Orthanc/OHIF et le déploiement restent à faire.
Licence des poids et validation médicale/réglementaire indispensables avant toute exploitation commerciale. Aucun achat ni déploiement externe réalisé.
