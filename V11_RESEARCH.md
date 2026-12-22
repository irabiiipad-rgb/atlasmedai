# V1.1 de recherche — premières pathologies et rapport
Sans GPU ni hébergement externe. Aucun usage clinique ou commercial, aucun diagnostic confirmé.

## Nouveau moteur 2D
- Liodon AI, dental-panoramic-detector (YOLO11n), https://huggingface.co/liodon-ai/dental-panoramic-detector ; révision 8bef2036b099e80e51f93f24de4b0c0edd366256 ; best.onnx SHA-256 4cee38b54203634d895ed30a8910f5d7c4cefe22b18f9116b5561d9dd6e83a71.
- Licence carte CC BY-NC 4.0 ; métadonnées ONNX AGPL-3.0 ; conditions d'exploitation commerciale non résolues. Modèle non inclus dans le ZIP. Il détecte des cadres sur panoramiques 2D, jamais sur les coupes ou projections CBCT. Aucune validation sur radiographies intraorales avec ce modèle.
- Pipeline CPU ONNX Runtime, aucun checkpoint pickle de ce modèle chargé. Contrôle SHA-256, dimensions et types de tenseurs, redimensionnement letterbox 640×640, RGB 0–1, NMS par classe (IoU .35), seuil .45 comme préconisé par la carte. Scores non calibrés, pas de probabilités médicales.
- Source de recherche : STS-2D-Tooth, Wang et al., Scientific Data 12, 117 (2025), DOI 10.1038/s41597-024-04306-9, licence CC BY 4.0 (source Zenodo 10597292, miroir https://huggingface.co/datasets/Angelou0516/STS-2D-Tooth). Les trois premières images adultes du parquet ont servi à un premier essai ; élargissement séquentiel aux dix premières images, sans choisir selon les scores. A_L_001 à A_L_010 ; hashes épinglés. Le masque fourni par ce jeu annote la dentition, pas les pathologies. Aucun calcul de précision, sensibilité ou spécificité.
- Les 10 panoramiques source et sorties JSON sont incluses avec attribution pour usage de recherche. 20 cadres carie, 13 cadres dent incluse, 0 cadre lésion périapicale au seuil retenu. Pas un comptage de dents uniques, ni des diagnostics. Les 2 premières images sans cadre ne sont pas des examens normaux confirmés. Le défaut visuel A_L_004 sert uniquement à montrer les contrôles ; tous les exemples sont accessibles.
- Ne pas utiliser ce modèle pour l'exploitation commerciale, même si les données sources du test sont CC BY. Examiner les droits séparément.

## Rapport et odontogramme
Le workspace autonome affiche les cadres, filtres par classe, score brut, et les résultats individuels par examen. Il permet de rédiger des notes temporaires séparées, exporter JSON et imprimer en PDF (fonction navigateur). Les rapports ne sont pas signés. Aucune association FDI des panoramiques et aucune fusion avec le ROI CBCT non correspondant.
L'odontogramme 32 positions est construit à partir des résultats réels de ToothSeg V1.0 : 13 régions, 9 classes distinctes, doublons 31, 33, 42, 44. Couleur grise = non évalué/non prédit, pas dent absente. Aucune pathologie 3D diagnostiquée. Le visualiseur 3D/MPR précédent est conservé.

## Adaptateur CBCT
pathology_cbct.py accepte des masques binaires externes d'un modèle réellement exécuté avec manifeste (modalité, modèle, hashes du modèle déclaré, de la source et du masque ; source alignée exactement, grille et métadonnées physiques contrôlées). Il calcule les régions, leurs volumes géométriques et les chevauchements avec les régions dentaires. Ni les chevauchements ni le volume n'établissent une pathologie ou son rattachement FDI. Cet adaptateur a été testé uniquement sur des tableaux synthétiques ; aucune inférence pathologique CBCT réelle n'est revendiquée. Les garde-fous du circuit DICOM V1.0 demeurent inchangés, circuit panoramique public séparé du circuit PACS synthétique.

## Reproduction
```
python -m pip install -r requirements.txt -r requirements-pathology-v11.txt
python pathology_pano.py /path/to/best.onnx example/pathology-v11/A_L_004.png example/pathology-v11/images_meta.json /tmp/result.json
python pathology_workspace.py example/pathology-v11 example/research-v1/case_report.json /tmp/workspace.html
python -m unittest discover -s tests -v
``` 
Le checkpoint ONNX est disponible auprès de l'auteur ; vérifier la licence, provenance et hash. L'application est réservée aux échantillons publics épinglés.
## Limites / suite
Le modèle de V1.1 est uniquement 2D et non commercial. Le modèle 3D NV-Segment-CT Core examiné annonce une classe lésion expérimentale sans validation de ce label, il n'a pas été intégré. Pas de CBCT pathologique préentraîné correspondant aux exigences identifié et testé. Recherche suivante : modèles CBCT spécialisés, données annotées avec autorisation, validation sur plusieurs dispositifs et protocoles. Aucune intégration clinique du rapport ni plan de traitement ; aucun serveur acheté ou loué.
