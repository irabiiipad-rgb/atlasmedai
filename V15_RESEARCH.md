# AtlasMedAI Dental V1.5 — recherche
## Poste de travail
Ouvrir `example/research-v15/viewer.html` dans un navigateur récent avec WebGL. Le fichier autonome inclut les sorties pré-calculées de segmentation du ROI public STS-3D-Tooth ROI_L_017, et le visualiseur MPR embarqué. Aucun GPU d'inférence requis pour consulter cet exemple.
- Interface originale AtlasMedAI en thème clair : reconstruction 3D, trois coupes MPR, odontogramme FDI, rapport et plan de revue.
- Clic sur une dent candidate : positionnement des coupes sur la région du masque et mise en évidence de la même région en 3D. Les doublons restent explicitement ambigus.
- Le rapport initialise automatiquement 32 positions FDI ; 9 candidates, 13 régions et 4 numérotations ambiguës dans cet exemple. Volume et boîte englobante du masque calculés à partir de la géométrie réelle. Les autres positions sont non évaluées, pas absentes.
- Ordre de revue technique pré-calculé : ambiguïté de numérotation puis contact avec la limite du ROI. La liste de contrôles est préremplie, en attente, sans priorité clinique. Aucun acte ni diagnostic suggéré automatiquement.
- Les rubriques d'observation, les mesures cliquées et le plan peuvent être renseignés par l'opérateur. Les modifications annulent l'attestation locale. Export JSON et impression. La session reste en mémoire : aucun stockage clinique ni signature électronique.
- Les exports DICOM multicouches V1.4 demeurent disponibles dans le pipeline et le dossier d'exemples. Le fichier HTML n'effectue pas une nouvelle inférence ni ne transmet directement des DICOM au PACS.
## Limites
Aucun nouveau modèle de pathologies 3D ni poids PAL-Net ajouté. Les marqueurs synthétiques sont masqués à l'ouverture et ne sont jamais des diagnostics. Champ d'acquisition partiel, masques et mesures non validés cliniquement. Usage recherche uniquement. La génération 3D et l'inférence pour de nouveaux examens nécessitent le pipeline serveur, les poids autorisés et un GPU approprié. La conformité DICOM et le comportement d'un PACS cible nécessitent une validation dédiée.
## Inspiration fonctionnelle
Organisation générale inspirée des fonctions publiques de Diagnocat (odontogramme, 3D/MPR, rapports), avec design distinct et indépendant : https://diagnocat.com/
## Reproduction et vérification
```sh
python research_workspace.py example/research-v13-input example/research-v15 --demo-overlay
python -m unittest discover -s tests -v
python tools/browser_smoke_v15.py
```
Pour le dernier test : installer Playwright et Chromium, ou définir CHROMIUM_EXECUTABLE. Les captures de test sont écrites dans /tmp.
