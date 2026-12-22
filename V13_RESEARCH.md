# V1.3 — Fusion des couches volumétriques (recherche)
Le modèle PAL-Net n'est pas encore disponible ; aucune inférence pathologique réelle, aucun diagnostic, aucune recommandation thérapeutique. La V1.3 avance indépendamment de ce blocage, sans GPU, à partir de la V1.2.

## Ce qui fonctionne
- Reprise du CBCT public partiel STS-3D-Tooth ROI_L_017 et des sorties anatomiques authentiques DentalSegmentator et ToothSeg de V1.0. Source et attribution : Wang et al., Scientific Data 12, 117 (2025), DOI 10.1038/s41597-024-04306-9, CC BY 4.0. Une seule région de champ partiel (115 × 115 × 172 voxels, espacement .35 mm), pas un CBCT complet.
- Deux repères sphériques artificiels géométriques, rose et orange, générés uniquement pour vérifier la fusion. Le statut pathologies reste not_evaluated. Repères désactivés à l'ouverture et nommés artificiels ; avertissements dans le viewer, sur la scène 3D et sur chacune des coupes.
- Couches indépendantes, contrôle opacité des dents ou de l'os, isolement des repères et dents, maillages STL LPS en mm, navigation 3D vers une coupe : clic "Voir dans les coupes" synchronise les trois plans sur un voxel du masque. Sélection des régions dans les MPR, superposition, masquage, volume géométrique du masque, chevauchement avec une région dentaire candidate et rapport JSON. Pas de rattachement FDI automatique, les doublons ToothSeg persistent et les attributs sont non validés. Ces volumes ne mesurent pas de lésions.
- Import de jusqu'à 4 masques externes (12 composantes maximum au total pour le viewer portable), sans les mélanger aux repères de test. Vérification SHA-256 de source, masque, classe, modalité, type, grille, valeurs binaires, index des instances et présence des déclarations de droits et de provenance du modèle. Les poids ne sont ni chargés ni vérifiés ici : le hash modèle est une déclaration, elle ne prouve pas l'authenticité de l'inférence. Un masque externe vide n'exclut pas de maladie. Un modèle externe réel n'a pas encore été testé. Les cas cliniques ou autres sources sont refusés par le hash source épinglé ; cette version sert au développement du viewer, pas à la généralisation multi-patient.
- Tests unitaires de l'import externe : uniquement masques artificiels déclarés comme fixtures, jamais d'output PAL-Net. Les scripts de préparation de données/entraînement V1.2 et les démonstrations DICOM historiques restent disponibles. Aucun changement du retour DICOM : export des nouvelles couches en SEG/SR reste une étape à valider séparément.

## Utiliser le viewer
Ouvrir example/research-v13/viewer.html (fichier autonome, hors ligne). Cliquer "Isoler repères et dents" pour afficher les deux formes, rotation à la souris, opacité réglable ; "Voir dans les coupes" sur une région ; le bouton de région en MPR permet de sauter à la position correspondante. Le JSON contient le statut recherche, les régions et leur provenance.

## Reproduire localement
Les fichiers minimaux de la source de recherche et des prédictions antérieures sont dans example/research-v13-input (pas de poids).
```
python -m pip install -r requirements.txt
python research_workspace.py example/research-v13-input /tmp/v13 --demo-overlay
python -m unittest discover -s tests -v
```

Pour un futur masque externe produit sur exactement cette même grille et source publique, avec droits et provenance documentés :
```
python research_workspace.py example/research-v13-input /tmp/v13external --overlay-manifest /path/manifest.json
```
Manifeste schema : overlay_manifest.example.json. Ne pas remplir avec de fausses déclarations pour simuler un résultat IA. On peut passer --overlay-manifest jusqu'à quatre fois. Pas de mélange avec --demo-overlay.

## Prochaine priorité
Après réception des poids PAL-Net : vérifier licence et sécurité du checkpoint, reproduire une vraie inférence, convertir/réaligner la sortie sur sa grille d'origine en documentant le transform, vérifier le résultat volumétrique puis étendre l'adaptateur à un cas complet autorisé. Tester la chaîne DICOM de ce modèle après validation de la provenance et de la géométrie. Location GPU seulement quand les entrées et modèles sont prêts.

## Tests réellement obtenus
41 tests automatisés réussis (38 régression V1.2 + 3 nouveaux groupes de tests). Un test Chromium/Playwright local avec WebGL logiciel vérifie l'affichage canvas, l'avertissement synthétique, l'isolation des régions, l'opacité des dents, la navigation parent vers MPR, la sélection de la seconde région, et l'absence d'erreur JS. Voir TESTS_V13.txt et BROWSER_SMOKE_V13.txt. Le script facultatif tools/browser_smoke_v13.py requiert Playwright et Chromium installé. Il ne démontre pas une validation clinique ni une compatibilité avec tous navigateurs.
