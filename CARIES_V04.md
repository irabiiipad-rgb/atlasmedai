# V0.4 — Caries 2D, preuve de fonctionnement locale

## Modèle
- Modèle de recherche choisi pour ce prototype : YOLOv8n-seg fine-tuné pour les radiographies bitewing/périapicales, publié par Sina-Imaginative.
- Source : https://github.com/Sina-Imaginative/dental-caries-detection
- Révision consultée : b7b438fe4ded284d63de8b9574acaea583a3b3d7
- Fichier : best.pt, 6.5 MiB. SHA-256 : 7d619ba220451897f0f1055ea98ea327b7dbc858930e1da717a6cecf2e6c9beb
- Classes réellement relues du réseau : 0 caries, 1 enamel. Le libellé enamel est gardé tel quel ; sa signification clinique précise reste à valider.
- Les poids tiers ne sont pas inclus. Aucun droit commercial n'a été vérifié pour ces poids ni pour le jeu de données ; les conditions Ultralytics AGPL/Enterprise sont aussi à examiner (https://www.ultralytics.com/license). Il s'agit uniquement d'un prototype de recherche, non commercial.
- La reconstruction repose sur le YAML YOLOv8n-seg empaqueté par Ultralytics, avec transfert strict des paramètres du checkpoint. Chargement limité au SHA-256 attendu et à une liste explicite de classes via torch.load weights_only=True ; ce contrôle ne constitue pas un audit de sécurité complet.

## Reproduction
Python 3.12, torch 2.16.0+cpu, torchvision 0.29.2+cpu, ultralytics 8.3.228. Installer PyTorch CPU via son index officiel, puis requirements.txt et requirements-caries.txt. Dans un environnement GPU, adapter PyTorch à CUDA ; cette variante reste non testée.
Télécharger best.pt de la révision ci-dessus après vérification de la provenance et des droits ; garder le fichier hors du projet.
    python demo_caries.py /chemin/best.pt example-reproduction
    python -m unittest discover -s tests -v

Le script démarre deux Storage SCP locaux, génère une radiographie fictive, l'envoie au premier SCP, réalise le traitement avec les vrais poids et renvoie au second SCP le SC et le SR. Vérification de tous les UID de retour.

## Résultat obtenu
Voir example/caries/test_report.json et TESTS_V04.txt. Une image source reçue, deux objets DICOM renvoyés, UID identiques aux sorties. Inférence CPU 0.102 s (appel predict seulement, matériel et image synthétique ; pas une estimation clinique). Aucun résultat de détection au seuil exploratoire 0.25. Cela n'indique ni absence de carie ni performance diagnostique. Le SC et le SR le signalent explicitement. Les annotations fictives à résultat positif sont testées séparément (alignement, score, pixel couleur, références source, transmission C-STORE). Aucune annotation de carie réelle sur image clinique n'a été validée.

## Flux
- Seule une image intra-orale synthétique originale, DX/IO, monochrome et mono-frame, est autorisée. La vue bitewing ou periapical est déclarée explicitement ; pas de reconnaissance automatique du type de vue.
- Normalisation min-max et inversion MONOCHROME1. Celle-ci est une hypothèse de prototype, non validée sur les appareils réels ni pour les traitements VOI LUT.
- Masques binaires source-alignés, scores bruts non assimilables à une probabilité de maladie, manifeste lié au SOP Instance UID exact.
- SC couleur et SR de recherche non vérifié, même Study Instance UID. Les masques sont conservés en NPY par le worker. Pas de SEG 2D à cette étape.
- En 2D, pano.py permet de réunir des masques de plusieurs modèles s'ils ciblent le même SOP Instance UID. En 3D, la fusion existante s'appuie sur la même grille physique. Pas de fusion arbitraire des résultats de 2D et de 3D.
- Aucun plan de traitement automatique. Aucun patient réel, aucune validation médicale, aucune mise en production, aucun PACS commercial ou Orthanc testé. Les cas réels devront être collectés et validés dans un cadre autorisé et sécurisé.

## Suite
1. Vérifier les droits et obtenir des données de test licites et désidentifiées, avec validation indépendante par dentistes ; ne pas utiliser de dossiers réels sur ce prototype.
2. Construire routeur DICOM par indication d'acquisition, automatisation de fin de série, file d'attente, historique, retransmission, erreurs, contrôle de doublons.
3. Essai complet ToothSeg sur GPU et test du PACS cible. Valider chaque SOP Class supportée (SC, SR, SEG).
4. Intégrer un module de synthèse des observations avec revue humaine ; un véritable plan de traitement ne peut pas être déduit des seules sorties de ces réseaux.
