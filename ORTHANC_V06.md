# V0.6 — PACS Orthanc + DICOMweb + OHIF

**Prototype de recherche local, exclusivement données synthétiques.** Ne pas envoyer de vrais dossiers patients.

## Intégration
- Orthanc 1.12.8, binaires officiels Linux Standard Base ; plugin DICOMweb 1.20 ; plugin officiel OHIF 1.6.
- Réception par Orthanc des examens scanner en C-STORE. Après déclaration explicite de la fin d'acquisition, le pont récupère la liste exacte des SOP Instance UID, crée le travail persistant V0.5, et demande à Orthanc de transférer les instances d'origine à ATLAS_AI.
- Orchestration V0.5 : DentalSegmentator CT et Caries AI 2D réels sur CPU. Retour des DICOM dérivés à Orthanc dans la même étude. Les objets dérivés ne sont jamais soumis au moteur.
- QIDO-RS recense études, séries, SOP UIDs ; WADO-RS récupère l'objet DICOM complet sous forme multipart. Contrôles d'identité, des références source SC/SEG et comparaison pixel par pixel avec sorties générées avant transfert.
- OHIF utilise le plugin DICOMweb dans Orthanc ; pas de serveur frontend propriétaire distinct. Le vrai viewer a été ouvert dans un navigateur Chromium. Les coupes CT et la radio intra-orale ont été rendues ; les résultats SC et SR CT ont été ouverts ; import et superposition SEG sur une coupe source effectivement observés. L'avertissement OHIF sur les couleurs SEG par défaut est attendu (pas de RecommendedDisplayCIELabValue dans l'export V0.5). Les couleurs de SEG peuvent donc différer du SC.
- Le dashboard V0.5 est conservé, mais n'est pas un dossier clinique ni une solution d'authentification.

## Résultats vérifiés
Deux études (CT synthétique 12 coupes et radio synthétique 1 image), 13 sources reçues. Orthanc a envoyé les sources à ATLAS_AI et reçu 16 objets dérivés : 12 SC + 1 SEG + 1 SR pour le CT, 1 SC + 1 SR pour la radio. Total 29 objets, 2 études, tous recensés par QIDO et récupérés par WADO ; aucun changement des pixels des objets de sortie. Cinq séries dérivées rejetées par le pont. Résultats de recherche uniquement.
20 tests unitaires/intégration réussis. Le test réel Orthanc est un scénario distinct. Temps worker local : 31,963 s CT et 2,106 s radio synthétique, ne représente pas une acquisition réelle.
Les résultats IA ne sont pas diagnostiquement significatifs : entrées volontairement artificielles. Caries AI n'a pas renvoyé de lésion ; ne pas interpréter cela comme l'absence de maladie.

## Reproduire
Python 3.12, Linux x86-64. Installer les dépendances décrites dans V0.4/V0.5, y compris PyTorch CPU, nnunetv2 2.6.2 et Ultralytics 8.3.228. Les binaires et poids ne sont pas redistribués.
Répertoire local de binaires (fichiers officiels consultables sur https://orthanc.uclouvain.be/downloads/linux-standard-base/) :
- https://orthanc.uclouvain.be/downloads/linux-standard-base/orthanc/1.12.8/Orthanc
- https://orthanc.uclouvain.be/downloads/linux-standard-base/orthanc-dicomweb/1.20/libOrthancDicomWeb.so
- https://orthanc.uclouvain.be/downloads/linux-standard-base/orthanc-ohif/1.6/libOrthancOHIF.so
SHA-256 observés dans ce test (empreintes locales, pas une preuve indépendante de signature) :
```
c62bc22c12c3ea4c47796c3105f5dea5aaf80d4a65e3093399e0d45ac2e0f2a4 Orthanc
acf9af8a4ed924bd622fd6d436f320c4c965457b062c68a5c1f98d5a1b0ad571 libOrthancDicomWeb.so
cda66677231bd6d804af0d205e719976d8f102f28b1d010f9edf49fd01e69a6b libOrthancOHIF.so
```
Rendre Orthanc exécutable. Vérifier les versions, l'origine et les droits/licences avant toute exploitation.
```sh
python -m unittest discover -s tests -v
python demo_orthanc.py /chemin/orthanc-bin /chemin/best.pt /chemin/Dataset111_453CT/nnUNetTrainer__nnUNetPlans__3d_fullres demo-v06
# Facultatif : test navigateur local sur la base créée par ce nouveau scénario :
python -m pip install playwright
python verify_ohif.py /chemin/orthanc-bin demo-v06 --chromium /chemin/chromium
```
Le scénario démarre puis arrête les services. Le rapport, les copies WADO des DICOM et les captures OHIF de notre test sont fournis ; le runtime Orthanc et son secret éphémère ne sont pas redistribués.

## Service manuel de test
- Définir une valeur aléatoire secrète dans ATLAS_ORTHANC_PASSWORD par une méthode locale sûre. Ne pas exposer ou partager le secret.
- Lancer `python orthanc_local.py --binary-dir /chemin/orthanc-bin --runtime pacs-test`.
- Copier config.v06.example.json en config.local.json, renseigner chemins des modèles. Lancer `python orchestrator.py --root ai-runtime --config config.local.json serve`. AE source = TEST_PACS (Orthanc), AE destination = TEST_PACS, port de retour 11113.
- Générer CT synthétique `python dental.py synthetic scanner` ; envoyer à Orthanc avec `python dental.py send scanner --port 11113 --called TEST_PACS --caller TEST_SCANNER`.
- Ouvrir Orthanc Explorer http://127.0.0.1:8042/app/explorer.html en atlas-test et mot de passe, ou OHIF http://127.0.0.1:8042/ohif/. Relever l'ID série Orthanc (pas SeriesInstanceUID).
- Après confirmation réelle que toute l'acquisition est présente dans Orthanc : `python orthanc_bridge.py --root ai-runtime --series ID_ORTHANC --confirm-complete`. Pour radio 2D ajouter --view bitewing ou periapical. Le signal de fin n'est pas déduit d'une temporisation ; en production un scanner, RIS ou passerelle devra le fournir.
- Vérifier les jobs http://127.0.0.1:8080/ et ouvrir l'étude dans OHIF. Après sélection de l'étude, double-cliquer la série SC, SR ou SEG ; confirmer l'import SEG à l'invitation du viewer. Le SEG dépend de la prise en charge du viewer. Sur OHIF de test, les masques sont bien superposés.

## Limites importantes
- Réseau de test local uniquement. HTTP avec authentification Basic sans TLS, pas d'authentification DICOM forte (AE/host uniquement), pas de multi-tenant, pas d'audit clinique, pas de conformité sécurité/réglementaire, pas de politique de rétention de production. Orthanc est un PACS de test et ses limites de capacité sont des valeurs de test. Ne pas publier les ports sur Internet ; isoler au niveau machine/pare-feu, les services natifs ne constituent pas une isolation réseau.
- Le bridge est déclenché explicitement après acquisition complète. Pas d'intégration constructeur, pas de MPPS ni de Storage Commitment. Ne pas supposer que StableSeries équivaut à une acquisition complète.
- Le retour C-STORE, QIDO et WADO est testé sur Orthanc uniquement. Aucun PACS commercial ou appareil CBCT propriétaire n'a été testé ; les SOP Classes et codecs doivent être vérifiés pour chaque cible.
- ToothSeg complet sur GPU, fusion réelle 3D multimodèle, caries CBCT 3D et plan de traitement restent à réaliser. La validation clinique indépendante et l'autorisation des licences restent indispensables avant l'exploitation commerciale.
- Aucun déploiement externe ni achat. Ne pas utiliser le viewer dans un contexte de diagnostic.

Le contrôle navigateur final a également confirmé le rendu SC et la lecture SR de la radio 2D. Le rapport report.json a été complété après inspection visuelle des captures réelles. Les fichiers ohif_ct_sc.png, ohif_seg_loaded.png, ohif_ct_sr.png, ohif_2d_sc.png et ohif_2d_sr.png sont des captures du véritable OHIF exécuté sur Orthanc (pas des maquettes). Les contours verts du SEG illustrent une réponse technique sur une forme géométrique, pas une anatomie réelle.
